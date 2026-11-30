"""Conector con el canal oficial de la Plataforma de Contratos Públicos de Galicia.

Su robots.txt no permite rastrear las fichas (/licitacion), pero la propia plataforma ofrece feeds RSS para
suscribirse (enlazados desde /subscricion, que sí permite) y uno de ellos está catalogado en datos.gob.es.
Esos feeds traen los datos de cada licitación, no los pliegos: los pliegos van a la cola de revisión humana.
"""
import html
import re
import xml.etree.ElementTree as ET

URL_RSS = "https://www.contratosdegalicia.gal/rss/ultimas-publicacions.rss"
FUENTE = "RSS oficial de la Plataforma de Contratos Públicos de Galicia"
MOTIVO_SIN_PLIEGOS = ("La Plataforma de Contratos Públicos de Galicia no ofrece un canal automatizado para los "
                      "pliegos y su robots.txt no permite rastrear las fichas.")
CAMPOS = {"Órgano de contratación": "organo", "Tipo de procedemento": "procedimiento", "Tipo de contrato": "tipo_contrato",
          "Importe": "importe", "Data de publicación na plataforma": "publicacion",
          "Data e hora límite de presentación de ofertas": "cierre"}


def id_galicia(enlace):
    m = re.search(r"contratosdegalicia\.gal/+licitacion\?N=(\d+)", enlace or "")
    return m.group(1) if m else None


def leer_rss(xml):
    """{id de la plataforma: datos} a partir del RSS oficial."""
    out = {}
    for it in ET.fromstring(xml).iter("item"):
        n = id_galicia(it.findtext("link"))
        if not n:
            continue
        d = {"enlace": (it.findtext("link") or "").strip(),
             "titulo": re.sub(r"\s*-\s*ID:\s*\d+\s*$", "", (it.findtext("title") or "").strip())}
        desc = html.unescape(it.findtext("description") or "")
        for clave, valor in re.findall(r"<b>([^<]+):</b>(.*?)</p>", desc, re.S):
            if clave.strip() in CAMPOS:
                d[CAMPOS[clave.strip()]] = " ".join(re.sub(r"<[^>]+>", " ", valor).split())
        for k in ("publicacion", "cierre"):  # "24-11-2026 13:25 Selo: PR RWEB01 …" → "24-11-2026 13:25"
            m = re.match(r"\d{2}-\d{2}-\d{4} \d{2}:\d{2}", d.get(k) or "")
            if m:
                d[k] = m.group(0)
        out[n] = d
    return out
