"""Pliegos: descarga, texto por página, páginas relevantes y validación del JSON extraído."""
import hashlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import requests

from feeds import UA
from filtro import _norm

# Castellano y catalán: más de la mitad de las candidatas vienen de plataformas autonómicas.
RE_RELEVANTE = re.compile(
    r"criteri|puntuaci|puntos|punts|formula|anormal|temerari|desproporcionad|presupuesto base|pressupost|"
    r"valor estimado|valor estimat|duracion|durada|plazo de ejecucion|termini d.execucio|prorroga|forma de pago|"
    r"pagament|abono|factura|presentacion de (ofertas|proposiciones)|presentacio de (les )?(ofertes|proposicions)|"
    r"solvencia|esquema nacional de seguridad|clasificacion|classificacio")
RE_PAGINA = re.compile(r"^=== Página (\d+) ===$", re.M)
RE_NOMBRE_PLIEGO = re.compile(r"pliego|pcap|clausulas|condiciones|plec|clausules")
# Datos clave publicados aparte del PCAP (Univ. Sevilla: "ANEXOS PCAP"; Santander: "Cuadro de características").
RE_ANEXO_CLAVE = re.compile(r"anexos?\b.*\b(pcap|pliego)|cuadro (de )?caracteristicas|caratula|quadre de caracteristiques")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def slug(l):
    base = re.sub(r"[^A-Za-z0-9_-]", "_", l.get("expediente") or "sin_expediente")[:50]
    return f"{base}-{hashlib.sha1(l['id'].encode()).hexdigest()[:6]}"


def tipo_fichero(b):
    cabeza = b[:1024]
    if b"%PDF" in cabeza:
        return "pdf"
    if cabeza.startswith(b"PK"):
        return "zip"
    if b"<html" in cabeza.lower() or b"<!doctype html" in cabeza.lower():
        return "html"
    return "bin"


def _a_elegir(l):
    docs = [d for d in l.get("docs") or [] if d.get("url") and d["tipo"] in ("PCAP", "PPT")]
    regla = RE_ANEXO_CLAVE if any(d["tipo"] == "PCAP" for d in docs) else RE_NOMBRE_PLIEGO
    docs += [d for d in l.get("docs") or []
             if d.get("url") and d["tipo"] == "OTRO" and regla.search(_norm(d.get("nombre") or ""))]
    return docs


def descargar_docs(l, dir_docs, get=requests.get, pausa=1.0):
    dir_docs = Path(dir_docs)
    dir_docs.mkdir(parents=True, exist_ok=True)
    out, cuenta = [], {}
    for d in _a_elegir(l):
        cuenta[d["tipo"]] = cuenta.get(d["tipo"], 0) + 1
        stem = f"{d['tipo']}_{cuenta[d['tipo']]}"
        previo = [p for p in dir_docs.glob(stem + ".*") if p.suffix != ".txt"]
        if previo:
            ruta = previo[0]
            formato = tipo_fichero(ruta.read_bytes())
        else:
            try:
                r = get(d["url"], headers={"User-Agent": UA}, timeout=120)
                r.raise_for_status()
            except Exception as e:  # un documento caído no tumba el lote; queda registrado
                out.append({**d, "ruta": None, "formato": "error", "error": str(e)[:200]})
                continue
            formato = tipo_fichero(r.content)
            ruta = dir_docs / f"{stem}.{formato}"
            ruta.write_bytes(r.content)
            time.sleep(pausa)
        out.append({**d, "ruta": str(ruta), "formato": formato})
    return out


RE_MANUAL = re.compile(r"^(PCAP|PPT|OTRO)_\d+\.(pdf|docx|zip)$", re.I)


def docs_manuales(dir_docs, ya):
    """Pliegos aportados por una persona (cola de revisión humana): ficheros TIPO_n.ext que no vienen del feed."""
    rutas = {str(Path(d["ruta"])) for d in ya if d.get("ruta")}
    out = []
    for p in sorted(Path(dir_docs).glob("*")):
        m = RE_MANUAL.match(p.name)
        if m and str(p) not in rutas:
            out.append({"tipo": m.group(1).upper(), "nombre": p.name, "url": None, "ruta": str(p),
                        "formato": tipo_fichero(p.read_bytes()[:1024]), "origen": "revisión humana"})
    return out


def _docx(ruta):
    with zipfile.ZipFile(ruta) as z:
        if "word/document.xml" not in z.namelist():
            return ""
        root = ET.fromstring(z.read("word/document.xml"))
    return "\n".join("".join(t.text or "" for t in p.iter(W + "t")) for p in root.iter(W + "p"))


def a_texto(ruta):
    ruta = Path(ruta)
    tipo = tipo_fichero(ruta.read_bytes()[:1024])
    if tipo == "zip":
        return _docx(ruta)
    if tipo != "pdf":
        return ""
    res = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(ruta), "-"], capture_output=True)
    paginas = res.stdout.decode("utf-8", errors="replace").split("\f")
    if paginas and not paginas[-1].strip():
        paginas.pop()
    return "\n".join(f"=== Página {n} ===\n{t}" for n, t in enumerate(paginas, 1))


def paginas_relevantes(texto):
    trozos = RE_PAGINA.split(texto)  # ["", "1", texto1, "2", texto2, ...]
    return "\n".join(f"=== Página {n} ===\n{t.strip()}" for n, t in zip(trozos[1::2], trozos[2::2])
                     if RE_RELEVANTE.search(_norm(t)))


ESQUEMA = {
    "expediente": str, "que_piden": str, "formula_precio": str, "baja_temeraria": str, "solvencia": str,
    "cuanto_pagan": ("duracion", "prorrogas", "forma_pago"),
    "cierre": ("fecha_hora", "donde"),
    "fuentes": ("que_piden", "cuanto_pagan", "baremo", "cierre"),
}


def validar_extract(d):
    errores = []
    for clave, regla in ESQUEMA.items():
        if clave not in d:
            errores.append(f"falta {clave}")
        elif regla is str:
            if not str(d[clave]).strip():
                errores.append(f"{clave} vacío")
        else:
            for sub in regla:
                if not str((d[clave] or {}).get(sub) or "").strip():
                    errores.append(f"falta {clave}.{sub}")
    if not d.get("baremo"):
        errores.append("falta baremo")
    else:
        for i, fila in enumerate(d["baremo"]):
            for sub in ("criterio", "puntos", "como_se_calcula"):
                if not str(fila.get(sub) or "").strip():
                    errores.append(f"baremo[{i}].{sub} vacío")
    lectura = d.get("mi_lectura") or {}
    if lectura.get("encaje") not in ("alto", "medio", "bajo"):
        errores.append(f"encaje inválido: {lectura.get('encaje')}")
    if not str(lectura.get("texto") or "").strip():
        errores.append("falta mi_lectura.texto")
    if not isinstance(d.get("alertas"), list):
        errores.append("falta alertas")
    return errores
