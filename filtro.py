"""Reglas de selección: publicadas el día, relacionadas con web/software/IA y por debajo del importe límite."""
import re
import unicodedata
from datetime import date, datetime

FECHA = date(2026, 11, 24)
LIMITE = 70_000.0

PALABRAS = r"web|pagina web|portal|sede electronica|software|aplicaci(on|ones)|aplicativo|apps?|intranet|" \
  r"plataforma (digital|web|tecnologica|electronica|online|informatica)|inteligencia artificial|ia generativa|" \
  r"chatbot|asistente virtual|machine learning|aprendizaje automatico|algoritmo|programa informatico|" \
  r"licencias? de (uso|software|soporte|suscripcion)|sistemas? de informacion|desarrollo informatico|" \
  r"ciberseguridad|big data|analitica de datos|comercio electronico|tienda (online|virtual)|e-?commerce|" \
  r"digitalizacion|transformacion digital|administracion electronica|gestor documental|erp|crm|cms|wordpress"
RE_PALABRAS = re.compile(rf"\b(?:{PALABRAS})\b")
RE_IA = re.compile(r"\bIA\b")  # sobre el título original: "IA" en mayúsculas, no "Mediateca"


def _norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


def _dt(s):
    return datetime.fromisoformat(s)


def _eur0(x):
    return f"{x:,.0f}".replace(",", ".") + " €"


def fecha_publicacion(l):
    """Primera fecha del anuncio de licitación (DOC_CN) en el perfil del contratante; si no hay, en cualquier medio."""
    cn = [a for a in l.get("anuncios") or [] if a.get("tipo") == "DOC_CN" and a.get("fecha")]
    perfil = [a for a in cn if "perfil" in (a.get("medio") or "").lower()]
    fechas = [a["fecha"][:10] for a in (perfil or cn)]
    return date.fromisoformat(min(fechas)) if fechas else None


def importe_base(l):
    if l.get("importe_sin_iva") is not None:
        return l["importe_sin_iva"], "sin_iva"
    if l.get("valor_estimado") is not None:
        return l["valor_estimado"], "valor_estimado"
    if l.get("importe_con_iva") is not None:
        return round(l["importe_con_iva"] / 1.21, 2), "con_iva/1.21"
    return None, "sin_importe"


def es_tic(l):
    for c in l.get("cpv") or []:
        if c.startswith(("72", "48")):
            return f"CPV {c}"
    titulo = l.get("titulo") or ""
    m = RE_PALABRAS.search(_norm(titulo))
    if m:
        return f"palabra: {m.group(0)}"
    if RE_IA.search(titulo):
        return "palabra: IA"
    return None


def ultima_version(lics, borrados):
    """Se queda con la versión más reciente de cada id; si un borrado es posterior, la licitación sale de las vivas."""
    vivas = {}
    for l in lics:
        actual = vivas.get(l["id"])
        if actual is None or _dt(l["updated"]) > _dt(actual["updated"]):
            vivas[l["id"]] = l
    eliminadas = {}
    for b in borrados:
        v = vivas.get(b["id"])
        if v and _dt(b["cuando"]) > _dt(v["updated"]):
            eliminadas[b["id"]] = vivas.pop(b["id"])
    return vivas, eliminadas


def _avisos(l, origen, limite):
    av = []
    if (l.get("importe_con_iva") or 0) >= limite:
        av.append(f"con IVA ≥ {_eur0(limite)}")
    if (l.get("valor_estimado") or 0) >= limite:
        av.append(f"valor estimado ≥ {_eur0(limite)}")
    if origen in ("valor_estimado", "con_iva/1.21"):
        av.append(f"importe deducido de {origen}")
    if l.get("estado") != "PUB":
        av.append(f"estado actual: {l.get('estado')}")
    return av


def seleccionar(vivas, fecha=FECHA, limite=LIMITE):
    embudo = {"entradas_vivas": len(vivas), "publicadas_dia": 0, "tic": 0, "bajo_limite": 0, "frontera": 0}
    candidatas, frontera = [], []
    for l in vivas.values():
        if fecha_publicacion(l) != fecha:
            continue
        embudo["publicadas_dia"] += 1
        motivo = es_tic(l)
        if not motivo:
            continue
        embudo["tic"] += 1
        base, origen = importe_base(l)
        d = {**l, "motivo_tic": motivo, "importe_base": base, "origen_importe": origen,
             "avisos": _avisos(l, origen, limite)}
        if base is not None and base < limite:
            embudo["bajo_limite"] += 1
            candidatas.append(d)
            continue
        lotes = [lo for lo in l.get("lotes") or []
                 if lo.get("importe_sin_iva") is not None and lo["importe_sin_iva"] < limite]
        if base is None:
            d["motivo_frontera"] = "sin importe en el feed"
        elif lotes:
            d["motivo_frontera"] = f"lote(s) < {_eur0(limite)}: " + "; ".join(lo["titulo"] or lo["id"] or "?" for lo in lotes)
        else:
            continue
        embudo["frontera"] += 1
        frontera.append(d)
    return {"embudo": embudo, "candidatas": candidatas, "frontera": frontera}
