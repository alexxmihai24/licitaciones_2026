"""Reglas de selección: publicadas el día, relacionadas con web/software/IA y por debajo del importe límite."""
import re
import unicodedata
from datetime import date, datetime

FECHA = date(2026, 11, 24)
LIMITE = 70_000.0

# Títulos en castellano, catalán y gallego (161 de las 575 del 24/11 vienen de plataformas autonómicas).
PALABRAS = r"webs?|pagina web|paxina web|portal|sede electronica|seu electronica|software|programari|" \
  r"aplicaci(on|ones|o|ons)|aplicativo|aplicatiu|apps?|intranet|" \
  r"plataforma (digital|web|tecnologica|electronica|online|informatica)|plataforma (para la |de )?gestion|" \
  r"inteligencia artificial|intel.?ligencia artificial|intelixencia artificial|ia generativa|" \
  r"chatbot|xatbot|asistente virtual|virtual(es)?|machine learning|aprendizaje automatico|algoritmo|" \
  r"programa informatico|licencias? de (software|soporte|suscripcion)|licencias? de uso de (software|programas?|aplicaci(on|ones))|" \
  r"sistemas? de informacion|sistemes d.informacio|desarrollo informatico|ciberseguridad|ciberseguretat|" \
  r"big data|analitica de datos|comercio electronico|comerc electronic|tienda (online|virtual)|e-?commerce|" \
  r"digitalizacion|digitalitzacio|transformacion digital|transformacio digital|entorno digital|" \
  r"administracion electronica|administracio electronica|gestor documental|erp|crm|cms|wordpress"
RE_PALABRAS = re.compile(rf"\b(?:{PALABRAS})\b")
RE_IA = re.compile(r"\bIA\b")  # sobre el título original: "IA" en mayúsculas, no "Mediateca"


def _norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


def _dt(s):
    return datetime.fromisoformat(s)


def _eur0(x):
    return f"{x:,.0f}".replace(",", ".") + " €"


def _eur2(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def iva_mal_rotulado(l):
    """El «sin IVA» del feed es el valor estimado × 1,21: imposible si fuera sin IVA (el presupuesto no supera al VE)."""
    sin, ve = l.get("importe_sin_iva"), l.get("valor_estimado")
    return bool(sin and ve and abs(sin - ve * 1.21) < 1)


def fecha_publicacion(l):
    """Primera fecha del anuncio de licitación (DOC_CN) en el perfil del contratante; si no hay, en cualquier medio."""
    cn = [a for a in l.get("anuncios") or [] if a.get("tipo") == "DOC_CN" and a.get("fecha")]
    perfil = [a for a in cn if "perfil" in (a.get("medio") or "").lower()]
    fechas = [a["fecha"][:10] for a in (perfil or cn)]
    return date.fromisoformat(min(fechas)) if fechas else None


def importe_base(l):
    # ponytail: 0,00 € cuenta como ausente (acuerdos marco y concesiones lo publican así)
    if l.get("importe_sin_iva"):
        return l["importe_sin_iva"], "sin_iva"
    if l.get("valor_estimado"):
        return l["valor_estimado"], "valor_estimado"
    if l.get("importe_con_iva"):
        return round(l["importe_con_iva"] / 1.21, 2), "con_iva/1.21"
    return None, "sin_importe"


def _previo_del_dia(l, fecha):
    """Anuncio previo (DOC_PIN*) publicado ese día: se cita como excluido, no es una licitación."""
    return any((a.get("tipo") or "").startswith("DOC_PIN") and (a.get("fecha") or "")[:10] == fecha.isoformat()
               for a in l.get("anuncios") or [])


def _solo_pliegos(l, fecha):
    """Sin anuncio de licitación (DOC_CN) pero con pliegos (DOC_CD) publicados ese día."""
    an = l.get("anuncios") or []
    return (not any(a.get("tipo") == "DOC_CN" for a in an)
            and any(a.get("tipo") == "DOC_CD" and (a.get("fecha") or "")[:10] == fecha.isoformat() for a in an))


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
    if iva_mal_rotulado(l):
        av.append(f"el importe «sin IVA» del feed ({_eur2(l['importe_sin_iva'])}) parece incluir el IVA: "
                  "es el valor estimado × 1,21")
    if l.get("estado") != "PUB":
        av.append(f"estado actual: {l.get('estado')}")
    return av


def _ficha(l, motivo, limite):
    base, origen = importe_base(l)
    return {**l, "motivo_tic": motivo, "importe_base": base, "origen_importe": origen,
            "avisos": _avisos(l, origen, limite)}


def seleccionar(vivas, fecha=FECHA, limite=LIMITE):
    embudo = {"entradas_vivas": len(vivas), "publicadas_dia": 0, "tic": 0, "bajo_limite": 0, "frontera": 0}
    candidatas, frontera, excluidas = [], [], []
    for l in vivas.values():
        if fecha_publicacion(l) != fecha:
            if l.get("estado") in ("PUB", "EV") and _solo_pliegos(l, fecha) and (motivo := es_tic(l)):
                d = _ficha(l, motivo, limite)
                d["motivo_frontera"] = ("sin anuncio de licitación: solo pliegos publicados el día "
                                        f"(procedimiento {l.get('procedimiento')})")
                embudo["frontera"] += 1
                frontera.append(d)
            elif _previo_del_dia(l, fecha) and (motivo := es_tic(l)):
                d = _ficha(l, motivo, limite)
                d["motivo_exclusion"] = "anuncio previo: todavía no es una licitación abierta"
                excluidas.append(d)
            continue
        embudo["publicadas_dia"] += 1
        motivo = es_tic(l)
        if not motivo:
            continue
        embudo["tic"] += 1
        d = _ficha(l, motivo, limite)
        base = d["importe_base"]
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
            d["motivo_exclusion"] = f"importe base {_eur2(base)} sin IVA ≥ {_eur0(limite)}"
            excluidas.append(d)
            continue
        embudo["frontera"] += 1
        frontera.append(d)
    return {"embudo": embudo, "candidatas": candidatas, "frontera": frontera, "excluidas": excluidas}
