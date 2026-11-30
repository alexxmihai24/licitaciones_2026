"""Informe del reto: Excel, mini web (HTML) y PDF a partir de data/."""
import html as H
import json
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from string import Template

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from filtro import FECHA, LIMITE, iva_mal_rotulado
from pliegos import slug

RAIZ = Path(__file__).parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
GRUPO = {"nucleo": "Núcleo", "periferico": "Periférica", "fuera": "Descartada"}
FMT_EUR = '#,##0.00 "€"'


def _codigos(nombre):
    """Lista oficial CODICE (genericode) → {código: nombre}. Bajada una vez a data/codigos/."""
    ruta = RAIZ / "data" / "codigos" / nombre
    if not ruta.exists():
        return {}
    out = {}
    for row in ET.parse(ruta).getroot().iter():
        if row.tag.endswith("Row"):
            vals = {v.get("ColumnRef"): v.findtext("{*}SimpleValue") for v in row if v.tag.endswith("Value")}
            out[vals.get("code")] = vals.get("nombre")
    return out


PROCEDIMIENTOS = _codigos("SyndicationTenderingProcessCode-2.07.gc")
# El feed usa el código 14, que no está en la lista oficial 2.07; los 4 pliegos que lo llevan citan el art. 159.6 LCSP.
PROCEDIMIENTOS_DEDUCIDOS = {"14": "Abierto simplificado abreviado (art. 159.6 LCSP)"}


# ---------- utilidades de formato ----------

def e(x):
    return H.escape("" if x is None else str(x))


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x else None


def eur(x):
    x = _num(x)
    return "No consta" if x is None else f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _txt(x):
    return "No consta" if x is None or not str(x).strip() else str(x).strip()


def _fecha_larga(d):
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _fecha_es(s):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?: (\d{2}:\d{2}))?", s or "")
    return (f"{m[3]}/{m[2]}/{m[1]}" + (f" {m[4]}" if m[4] else "")) if m else None


def _ex(f):
    return f.get("extract") or {}


def _sin_iva(f):
    pliego = _num((_ex(f).get("cuanto_pagan") or {}).get("sin_iva"))
    if pliego:
        return pliego
    if iva_mal_rotulado(f):  # el feed rotula como «sin IVA» un importe con IVA
        return round(f["importe_sin_iva"] / 1.21, 2)
    return _num(f.get("importe_base"))


def _con_iva(f):
    return _num((_ex(f).get("cuanto_pagan") or {}).get("con_iva")) or _num(f.get("importe_con_iva"))


def _cierre_txt(f):
    t = (_ex(f).get("cierre") or {}).get("fecha_hora")
    return t if t and t != "No consta" else (_fecha_es(f.get("cierre")) or "No consta")


def _dia_cierre(f):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", (_ex(f).get("cierre") or {}).get("fecha_hora") or "")
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    return date.fromisoformat(f["cierre"][:10]) if f.get("cierre") else None


def _encaje(f):
    return (_ex(f).get("mi_lectura") or {}).get("encaje")


def _proc(f):
    c = f.get("procedimiento")
    if not c:
        return "No consta"
    return PROCEDIMIENTOS.get(c) or PROCEDIMIENTOS_DEDUCIDOS.get(c) or f"código {c} (no figura en la lista oficial)"


def _plataforma(f):
    return "PLACSP" if f.get("fuente") == "placsp" else "la plataforma autonómica"


def _hoy(datos):
    return date.fromisoformat(datos["generado"][:10])


# ---------- carga ----------

def cargar(dir_data):
    dir_data = Path(dir_data)
    leer = lambda n: json.loads((dir_data / n).read_text(encoding="utf-8"))
    sel, tri = leer("seleccion.json"), leer("triaje.json")
    notas = leer("notas.json") if (dir_data / "notas.json").exists() else {"nota": "", "top": []}
    fichas, fuera = [], []
    for c in sel["candidatas"]:
        t = tri.get(c["id"]) or {"grupo": "sin triaje", "motivo": ""}
        f = {**c, "slug": slug(c), "grupo": t["grupo"], "motivo_grupo": t["motivo"]}
        ruta = dir_data / "extract" / f"{f['slug']}.json"
        f["extract"] = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None
        (fuera if t["grupo"] == "fuera" else fichas).append(f)
    orden = {"nucleo": 0, "periferico": 1}
    fichas.sort(key=lambda f: (orden.get(f["grupo"], 2), f.get("cierre") or "9999"))
    opcional = lambda n: leer(n) if (dir_data / n).exists() else {}
    return {"generado": datetime.now().isoformat(timespec="seconds"), "embudo": sel["embudo"],
            "licitaciones": fichas, "frontera": sel["frontera"], "fuera": fuera,
            "excluidas": sel.get("excluidas") or [], "notas": notas,
            "revision_humana": opcional("revision_humana.json"), "autonomicas": opcional("autonomicas.json")}


# ---------- Excel ----------

COLS = [("Grupo", 12), ("Encaje", 9), ("Expediente", 24), ("Órgano de contratación", 36), ("Título", 52),
        ("Enlace", 11), ("Plataforma", 14), ("CPV", 16), ("Procedimiento", 20), ("Importe sin IVA", 16),
        ("Importe con IVA", 16), ("Valor estimado", 16), ("Duración", 26), ("Prórrogas", 30), ("Forma de pago", 38),
        ("Cierre", 18), ("Dónde se presenta", 38), ("Qué piden", 66), ("Fórmula del precio", 46),
        ("Baja temeraria", 54), ("Solvencia", 54), ("Mi lectura", 66), ("Alertas", 50), ("Fuentes", 40)]


def _hoja(wb, titulo, cols, primera=False):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = titulo
    ws.append([c for c, _ in cols])
    for i, (_, ancho) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = ancho
        celda = ws.cell(row=1, column=i)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="4A3AA7")
        celda.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    return ws


def _cerrar_hoja(ws, eur_cols=()):
    ws.auto_filter.ref = ws.dimensions
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if c.column in eur_cols and isinstance(c.value, (int, float)):
                c.number_format = FMT_EUR


def _enlazar(ws, fila, col, url):
    if url:
        ws.cell(fila, col).hyperlink = url
        ws.cell(fila, col).font = Font(color="4A3AA7", underline="single")


def excel(datos, ruta):
    wb = Workbook()
    ws = _hoja(wb, "Licitaciones", COLS, primera=True)
    sin_pliego = datos["notas"].get("sin_pliego") or {}
    for f in datos["licitaciones"]:
        ex = _ex(f)
        cp, ci = ex.get("cuanto_pagan") or {}, ex.get("cierre") or {}
        alertas = (ex.get("alertas") or []) + (f.get("avisos") or [])
        if not ex:
            alertas.append(sin_pliego.get(f["slug"]) or _motivo_sin_extract(f))
        ws.append([GRUPO.get(f["grupo"], f["grupo"]), _txt(_encaje(f)), f["expediente"], f["organo"], f["titulo"],
                   "Abrir", "PLACSP" if f["fuente"] == "placsp" else "Autonómica", " ".join(f.get("cpv") or []),
                   _proc(f), _sin_iva(f) or "No consta", _con_iva(f) or "No consta",
                   _num(f.get("valor_estimado")) or "No consta", _txt(cp.get("duracion")), _txt(cp.get("prorrogas")),
                   _txt(cp.get("forma_pago")), _cierre_txt(f), _txt(ci.get("donde")), _txt(ex.get("que_piden")),
                   _txt(ex.get("formula_precio")), _txt(ex.get("baja_temeraria")), _txt(ex.get("solvencia")),
                   _txt((ex.get("mi_lectura") or {}).get("texto")), "; ".join(alertas) or "Sin alertas",
                   "; ".join(f"{k}: {v}" for k, v in (ex.get("fuentes") or {}).items()) or "No consta"])
        _enlazar(ws, ws.max_row, 6, f.get("enlace"))
    _cerrar_hoja(ws, eur_cols=(10, 11, 12))

    wb_b = _hoja(wb, "Baremos", [("Expediente", 24), ("Título", 50), ("Criterio", 46), ("Puntos", 10),
                                 ("Cómo se calcula", 80)])
    for f in datos["licitaciones"]:
        for b in _ex(f).get("baremo") or []:
            wb_b.append([f["expediente"], f["titulo"], _txt(b.get("criterio")), _txt(b.get("puntos")),
                         _txt(b.get("como_se_calcula"))])
    _cerrar_hoja(wb_b)

    wf = _hoja(wb, "Frontera", [("Expediente", 24), ("Título", 56), ("Órgano de contratación", 36),
                                ("Importe sin IVA", 16), ("Cierre", 18), ("Motivo", 70), ("Enlace", 11)])
    otras = [(f, f.get("motivo_frontera")) for f in datos["frontera"]]
    otras += [(f, f"Descartada en el triaje: {f.get('motivo_grupo')}") for f in datos["fuera"]]
    otras += [(f, f"Excluida: {f.get('motivo_exclusion')}") for f in datos.get("excluidas") or []]
    for f, motivo in otras:
        wf.append([f["expediente"], f["titulo"], f["organo"], _num(f.get("importe_base")) or "No consta",
                   _fecha_es(f.get("cierre")) or "No consta", _txt(motivo), "Abrir"])
        _enlazar(wf, wf.max_row, 7, f.get("enlace"))
    _cerrar_hoja(wf, eur_cols=(4,))

    wm = _hoja(wb, "Método", [("Paso", 34), ("Detalle", 110)])
    for fila in _metodo_filas(datos):
        wm.append(list(fila))
    _cerrar_hoja(wm)
    wb.save(ruta)


def _metodo_filas(datos):
    em = datos["embudo"]
    return [
        ("Fuente", "Feeds ATOM oficiales de la Plataforma de Contratación del Sector Público: perfiles de contratante "
                   "(sindicación 643) y plataformas autonómicas agregadas (sindicación 1044)."),
        ("Entradas leídas", f"{em.get('entradas_leidas', 'No consta')} (actualizaciones del 22/11 al 29/11/2026)"),
        ("Licitaciones distintas", f"{em.get('entradas_vivas')} (última versión de cada una)"),
        ("Publicadas el 24/11", f"{em.get('publicadas_dia')} (anuncio de licitación en el perfil del contratante)"),
        ("Web, software o IA", f"{em.get('tic')} (CPV 72* o 48*, o palabras clave en el título)"),
        ("Por debajo de 70.000 € sin IVA", str(em.get("bajo_limite"))),
        ("Tras el triaje", f"{len(datos['licitaciones'])} ({len(datos['fuera'])} descartadas por no ser software)"),
        ("Casos frontera", f"{em.get('frontera')} (lotes por debajo del límite o sin anuncio de licitación)"),
        ("Importe", "Presupuesto base de licitación sin IVA. Se avisa cuando el importe con IVA o el valor estimado "
                    "superan 70.000 €."),
        ("Pliegos", "PCAP y PPT descargados desde los enlaces del propio feed; texto con pdftotext; lectura con "
                    "subagentes de Claude Code, citando página."),
        ("Revisión humana", "; ".join(f"{s}: {r.get('estado')}" for s, r in (datos.get("revision_humana") or {}).items())
                            or "Ninguna licitación la necesitó"),
        ("Generado", datos["generado"]),
    ]


# ---------- HTML ----------

def _medidor(enc):
    n = {"alto": 3, "medio": 2, "bajo": 1}.get(enc, 0)
    barras = "".join('<b class="on"></b>' if i < n else "<b></b>" for i in range(3))
    return f'<span class="encaje"><span class="medidor" aria-hidden="true">{barras}</span>{e(enc or "sin leer")}</span>'


def _regla(fichas, hoy):
    dias = [(f, _dia_cierre(f)) for f in fichas]
    dias = [(f, d) for f, d in dias if d]
    if not dias:
        return ""
    ini, fin = FECHA, max(d for _, d in dias) + timedelta(days=2)
    span = max((fin - ini).days, 1)
    pos = lambda d: f"{100 * (d - ini).days / span:.2f}%"
    pila, puntos = {}, []
    for f, d in sorted(dias, key=lambda x: (x[1], x[0]["grupo"])):
        fila = pila.get(d, 0)
        pila[d] = fila + 1
        clases = ["punto"] + (["nucleo"] if f["grupo"] == "nucleo" else []) + (["urgente"] if 0 <= (d - hoy).days <= 3 else [])
        etiqueta = f"{f['titulo'][:90]}, cierra el {d:%d/%m}"
        puntos.append(f'<a class="{" ".join(clases)}" href="#{e(f["slug"])}" style="left:{pos(d)};--fila:{fila}" '
                      f'title="{e(etiqueta)}" aria-label="{e(etiqueta)}"></a>')
    marcas = "".join(f'<span class="dia{" alt" if i % 2 else ""}" style="left:{pos(d)}">{d:%d/%m}</span>'
                     for i, d in enumerate(sorted(pila)))
    hoy_html = (f'<span class="pasado" style="width:{pos(hoy)}"></span>'
                f'<span class="hoy" style="left:{pos(hoy)}"><span>hoy, {hoy:%d/%m}</span></span>') if ini <= hoy <= fin else ""
    abiertas = sum(1 for _, d in dias if d >= hoy)
    return (f'<figure class="plazos"><div class="regla-scroll"><div class="regla">{hoy_html}'
            f'<span class="inicio">publicadas el {ini:%d/%m}</span><div class="eje"></div>{marcas}{"".join(puntos)}</div></div>'
            '<div class="leyenda"><span><i class="nucleo"></i>núcleo: desarrollo, web o IA</span>'
            '<span><i></i>periférica: licencias, SaaS o soporte</span><span><i class="urgente"></i>cierra en 3 días o menos</span></div>'
            f'<figcaption>Cada punto es una licitación, colocada en su fecha de cierre. {abiertas} de {len(dias)} '
            f'siguen abiertas a {hoy:%d/%m/%Y}. Pulsa un punto para ir a su ficha.</figcaption></figure>')


def _corto(t, n=170):
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def _lista(fichas, hoy):
    filas = []
    for f in fichas:
        d = _dia_cierre(f)
        urg = ' class="urgente"' if d and 0 <= (d - hoy).days <= 3 else ""
        filas.append(f'<tr><td><a href="#{e(f["slug"])}">{e(f["expediente"])}</a></td><td>{e(f["organo"])}</td>'
                     f'<td>{e(_corto(f["titulo"]))}</td><td class="num cifra">{e(eur(_sin_iva(f)))}</td>'
                     f'<td{urg}>{e(_cierre_txt(f))}</td><td>{_medidor(_encaje(f))}</td></tr>')
    return ('<table class="lista"><thead><tr><th>Expediente</th><th>Órgano de contratación</th><th>Objeto</th>'
            '<th class="num">Importe sin IVA</th><th>Cierre</th><th>Encaje</th></tr></thead>'
            f'<tbody>{"".join(filas)}</tbody></table>')


def _top(datos):
    por_slug = {f["slug"]: f for f in datos["licitaciones"]}
    items = []
    for t in datos["notas"].get("top") or []:
        f = por_slug.get(t.get("slug"))
        if f:
            items.append(f'<li><a href="#{e(f["slug"])}">{e(f["titulo"][:140])}</a><br>'
                         f'<span class="cifra">{e(f["organo"])}, {e(eur(_sin_iva(f)))}, cierra el {e(_cierre_txt(f))}</span>'
                         f'<p>{e(t.get("porque"))}</p></li>')
    return f'<ol class="top">{"".join(items)}</ol>' if items else "<p>Sin prioridades marcadas.</p>"


def _bloque(titulo, cuerpo, fuente=None, ancho=False):
    pie = f'<p class="fuente">Fuente: {e(fuente)}</p>' if fuente else ""
    return f'<section class="bloque{" ancho" if ancho else ""}"><h4>{e(titulo)}</h4>{cuerpo}{pie}</section>'


def _motivo_sin_extract(f):
    if not f.get("docs"):
        return "El feed oficial no enlaza los pliegos de esta licitación."
    return "Los pliegos de esta licitación no se pudieron leer de forma automática."


def _plazo(faltan):
    if faltan is None:
        return ""
    if faltan < 0:
        return " (cerrada)"
    return " (cierra hoy)" if faltan == 0 else (" (en 1 día)" if faltan == 1 else f" (en {faltan} días)")


def _autonomica(a):
    if not a:
        return ""
    partes = [f"procedimiento {a['procedimiento']}" if a.get("procedimiento") else "",
              f"publicada el {a['publicacion']}" if a.get("publicacion") else "",
              f"cierre {a['cierre']}" if a.get("cierre") else "",
              f"importe {a['importe']}" if a.get("importe") else ""]
    return f'<p class="fuente">{e(a.get("fuente"))}: {e("; ".join(p for p in partes if p))}.</p>'


def _cola(datos):
    por_slug = {f["slug"]: f for f in datos["licitaciones"]}
    filas = []
    for s, r in (datos.get("revision_humana") or {}).items():
        f = por_slug.get(s)
        if f:
            docs = ", ".join(r.get("documentos") or []) or "sin documentos todavía"
            filas.append(f'<tr><td><a href="#{e(s)}">{e(f["expediente"])}</a></td><td>{e(_corto(f["titulo"], 120))}</td>'
                         f'<td>{e(r.get("motivo"))}</td><td>{e(r.get("estado"))}: {e(docs)}</td></tr>')
    intro = ('<p class="intro">Lo que el sistema no puede obtener por un canal automatizado y legítimo pasa a una '
             f'persona, con el enlace directo. En esta tirada: {len(filas)} de {len(datos["licitaciones"])}.</p>')
    return intro + _tabla_simple(filas, ["Expediente", "Objeto", "Motivo", "Estado"])


def _ficha(f, hoy, sin_pliego, auto=None):
    ex = _ex(f)
    cp, ci, fu = ex.get("cuanto_pagan") or {}, ex.get("cierre") or {}, ex.get("fuentes") or {}
    d = _dia_cierre(f)
    faltan = (d - hoy).days if d else None
    plazo = _plazo(faltan)
    urg = ' class="urgente"' if faltan is not None and 0 <= faltan <= 3 else ""
    cab = (f'<header><p class="pestana"><span>Expediente</span>{e(f["expediente"])}</p>'
           f'<h3 title="{e(f["titulo"])}">{e(_corto(f["titulo"], 220))}</h3>'
           f'<p class="organo">{e(f["organo"])}. <a class="plataforma" href="{e(f["enlace"])}">Ver la licitación en {e(_plataforma(f))}</a></p>'
           '<dl class="claves">'
           f'<div><dt>Importe sin IVA</dt><dd class="cifra">{e(eur(_sin_iva(f)))}</dd></div>'
           f'<div><dt>Cierre</dt><dd{urg}>{e(_cierre_txt(f))}{e(plazo)}</dd></div>'
           f'<div><dt>Procedimiento</dt><dd>{e(_proc(f))}</dd></div>'
           f'<div><dt>Encaje para Impulsax</dt><dd>{_medidor(_encaje(f))}</dd></div></dl></header>')
    avisos = f.get("avisos") or []
    pie = (f'<p class="pie-ficha">{e(GRUPO.get(f["grupo"], f["grupo"]))}: {e(f.get("motivo_grupo"))} '
           f'Seleccionada por {e(f.get("motivo_tic"))}; CPV {e(" ".join(f.get("cpv") or []))}.'
           + (f' Avisos del feed: {e("; ".join(avisos))}.' if avisos else "") + "</p>" + _autonomica(auto))
    if not ex:
        motivo = sin_pliego.get(f["slug"]) or _motivo_sin_extract(f)
        return (f'<article class="ficha {e(f["grupo"])}" id="{e(f["slug"])}">{cab}'
                f'<p class="aviso">{e(motivo)} Con IVA: {e(eur(_con_iva(f)))}; valor estimado: '
                f'{e(eur(f.get("valor_estimado")))}; cierre según el anuncio: {e(_cierre_txt(f))}.</p>{pie}</article>')
    lectura = (f'<section class="lectura"><h4>Mi lectura</h4><p>{e(_txt((ex.get("mi_lectura") or {}).get("texto")))}</p></section>')
    dinero = ('<dl>'
              f'<dt>Sin IVA</dt><dd class="cifra">{e(eur(cp.get("sin_iva")))}</dd>'
              f'<dt>Con IVA</dt><dd class="cifra">{e(eur(cp.get("con_iva")))}</dd>'
              f'<dt>Duración</dt><dd>{e(_txt(cp.get("duracion")))}</dd>'
              f'<dt>Prórrogas</dt><dd>{e(_txt(cp.get("prorrogas")))}</dd>'
              f'<dt>Forma de pago</dt><dd>{e(_txt(cp.get("forma_pago")))}</dd></dl>')
    filas = "".join(f'<tr><td>{e(_txt(b.get("criterio")))}</td><td class="num">{e(_txt(b.get("puntos")))}</td>'
                    f'<td>{e(_txt(b.get("como_se_calcula")))}</td></tr>' for b in ex.get("baremo") or [])
    baremo = ('<table><thead><tr><th>Criterio</th><th class="num">Puntos</th><th>Cómo se calcula</th></tr></thead>'
              f'<tbody>{filas}</tbody></table>'
              f'<p class="formula"><strong>Fórmula del precio.</strong> {e(_txt(ex.get("formula_precio")))}</p>'
              f'<p><strong>Baja temeraria.</strong> {e(_txt(ex.get("baja_temeraria")))}</p>')
    cierre = f'<p>{e(_txt(ci.get("fecha_hora")))}</p><p>{e(_txt(ci.get("donde")))}</p>'
    alertas = ex.get("alertas") or []
    bloques = (_bloque("Qué piden", f'<p>{e(_txt(ex.get("que_piden")))}</p>', fu.get("que_piden"))
               + _bloque("Cuánto pagan", dinero, fu.get("cuanto_pagan"))
               + _bloque("Baremo", baremo, fu.get("baremo"), ancho=True)
               + _bloque("Cierre", cierre, fu.get("cierre"))
               + _bloque("Solvencia", f'<p>{e(_txt(ex.get("solvencia")))}</p>')
               + (_bloque("Alertas", '<ul class="alertas">' + "".join(f"<li>{e(a)}</li>" for a in alertas) + "</ul>",
                          ancho=True) if alertas else ""))
    return (f'<article class="ficha {e(f["grupo"])}" id="{e(f["slug"])}">{cab}{lectura}'
            f'<div class="bloques">{bloques}</div>{pie}</article>')


def _tabla_simple(filas, cabecera):
    if not filas:
        return "<p>Ninguna.</p>"
    th = "".join(f'<th{" class=num" if c == "Importe sin IVA" else ""}>{e(c)}</th>' for c in cabecera)
    return f'<table><thead><tr>{th}</tr></thead><tbody>{"".join(filas)}</tbody></table>'


def _frontera(datos):
    def fila(f, motivo):
        return (f'<tr><td><a href="{e(f["enlace"])}">{e(f["expediente"])}</a></td><td>{e(_corto(f["titulo"], 220))}</td>'
                f'<td class="num cifra">{e(eur(f.get("importe_base")))}</td><td>{e(motivo)}</td></tr>')
    cab = ["Expediente", "Objeto", "Importe sin IVA", "Motivo"]
    return ("<h3>Casos frontera</h3>"
            + _tabla_simple([fila(f, f.get("motivo_frontera")) for f in datos["frontera"]], cab)
            + '<h3 style="margin-top:28px">Descartadas en el triaje</h3>'
            + _tabla_simple([fila(f, f.get("motivo_grupo")) for f in datos["fuera"]], cab)
            + '<h3 style="margin-top:28px">Excluidas por importe o por ser anuncio previo</h3>'
            + '<p class="intro">Del mismo día y del mismo tema, fuera por la regla del reto. Están aquí para que se puedan contrastar.</p>'
            + _tabla_simple([fila(f, f.get("motivo_exclusion")) for f in datos.get("excluidas") or []], cab))


def _metodo(datos):
    em = datos["embudo"]
    pasos_embudo = [
        (em.get("entradas_leidas"), "entradas leídas en los dos feeds oficiales (22–29/11)"),
        (em.get("entradas_vivas"), "licitaciones distintas, en su última versión"),
        (em.get("publicadas_dia"), "con anuncio de licitación publicado el 24/11"),
        (em.get("tic"), "de web, software o IA, por CPV o por título"),
        (em.get("bajo_limite"), "por debajo de 70.000 € sin IVA"),
        (len(datos["licitaciones"]), "tras el triaje: núcleo y periféricas"),
    ]
    embudo = "".join(f'<li><strong class="cifra">{e(f"{n:,}".replace(",", ".") if isinstance(n, int) else n)}</strong>'
                     f'<span>{e(t)}</span></li>' for n, t in pasos_embudo if n is not None)
    pasos = [
        "Fuente oficial: los feeds ATOM de datos abiertos de la Plataforma de Contratación del Sector Público. "
        "Por el art. 347 de la LCSP, toda licitación española acaba ahí, directa o agregada desde las plataformas "
        "autonómicas. Por eso basta con dos feeds: el de perfiles de contratante y el de plataformas agregadas.",
        "Fecha: cuenta la del anuncio de licitación en el perfil del contratante. Si una licitación se rectificó "
        "después, manda la primera fecha.",
        "Tema: CPV 72 (servicios TI) o 48 (software), o palabras clave en el título en castellano, catalán y gallego. "
        "Después, Claude Code clasificó cada candidata con un motivo de una línea: núcleo (desarrollo, web o IA), "
        "periféricas (licencias, SaaS, soporte) o fuera. La clasificación está en data/triaje.json para revisarla.",
        "Importe: presupuesto base de licitación sin IVA por debajo de 70.000 €. Aviso cuando con IVA o el valor estimado "
        "superan esa cifra; las licitaciones mayores con lotes pequeños van a frontera.",
        "Pliegos: descargué el PCAP y el PPT desde los enlaces del propio feed, saqué el texto página a página y lo "
        "leyeron subagentes de Claude Code en paralelo, con la obligación de citar página y escribir «No consta» antes que inventar.",
        "Verificación: validación automática del esquema de cada ficha y contraste de una muestra (3 fichas) con el texto del pliego.",
    ]
    limites = datos["notas"].get("limites") or []
    return (f'<ol class="embudo">{embudo}</ol>'
            '<h3 style="margin-top:36px">Los pasos</h3>'
            f'<ol class="pasos">{"".join(f"<li>{e(p)}</li>" for p in pasos)}</ol>'
            + (f'<h3 style="margin-top:28px">Límites que conviene saber</h3><ul class="pasos">'
               f'{"".join(f"<li>{e(x)}</li>" for x in limites)}</ul>' if limites else ""))


def html(datos, ruta):
    hoy = _hoy(datos)
    fichas = datos["licitaciones"]
    notas = datos["notas"]
    n_nucleo = sum(1 for f in fichas if f["grupo"] == "nucleo")
    intro = (f"{len(fichas)} licitaciones: {n_nucleo} de núcleo (desarrollo, web o IA) y {len(fichas) - n_nucleo} "
             "periféricas (licencias, SaaS o soporte), ordenadas por grupo y fecha de cierre. Importes sin IVA según el "
             "pliego o, si no hay pliego, según el anuncio.")
    parrafos = [p.strip() for p in (notas.get("nota") or "").split("\n\n") if p.strip()]
    nota = "".join(f"<p>{e(p)}</p>" for p in parrafos)
    autor = notas.get("autor") or "Alexandru"
    if nota:
        nota += f'<p class="firma">{e(autor)}</p>'
    repo = notas.get("repo")
    pie = (f"Preparado por {e(autor)} para Impulsax, proceso FDE de licitaciones. Generado el "
           f"{e(_fecha_larga(hoy))} con el pipeline del repositorio"
           + (f' <a href="{e(repo)}">{e(repo)}</a>.' if repo else ".")
           + " Datos: Plataforma de Contratación del Sector Público (datos abiertos).")
    limite_txt = eur(LIMITE).replace(",00", "")
    t = Template((RAIZ / "plantilla.html").read_text(encoding="utf-8"))
    Path(ruta).write_text(t.substitute(
        titulo_pagina=e(f"Licitaciones TIC del {FECHA:%d/%m/%Y} por debajo de {limite_txt}"),
        descripcion=e(intro),
        fecha_larga=e(f"Informe para Impulsax, preparado el {_fecha_larga(hoy)}"),
        titular=e(f"Licitaciones de web, software e IA publicadas el {_fecha_larga(FECHA)}, por debajo de {limite_txt}"),
        nota=nota,
        regla=_regla(fichas, hoy),
        intro_lista=e(intro),
        lista=_lista(fichas, hoy),
        top=_top(datos),
        cola=_cola(datos),
        fichas="".join(_ficha(f, hoy, notas.get("sin_pliego") or {}, (datos.get("autonomicas") or {}).get(f["slug"]))
                       for f in fichas),
        frontera=_frontera(datos),
        metodo=_metodo(datos),
        pie=pie,
    ), encoding="utf-8")


# ---------- PDF ----------

def pdf(ruta_html, ruta_pdf, espera=90):
    # Perfil propio: si no, Edge headless delega en la ventana de Edge abierta y sale sin imprimir.
    # El lanzador de Edge vuelve antes de que el proceso hijo escriba el PDF: se espera a que el fichero se estabilice.
    ruta_pdf = Path(ruta_pdf).resolve()
    ruta_pdf.unlink(missing_ok=True)
    perfil = tempfile.mkdtemp(prefix="edge-pdf-")
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=15000",
                    f"--user-data-dir={perfil}", f"--print-to-pdf={ruta_pdf}", Path(ruta_html).resolve().as_uri()],
                   check=True, timeout=180, capture_output=True)
    previo = -1
    for _ in range(espera):
        tam = ruta_pdf.stat().st_size if ruta_pdf.exists() else -1
        if tam > 0 and tam == previo:
            return ruta_pdf
        previo = tam
        time.sleep(1)
    raise RuntimeError(f"Edge no generó {ruta_pdf} en {espera} s")
