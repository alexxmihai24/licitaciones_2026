"""Recorre la cadena de páginas ATOM (rel="next") de los feeds oficiales de PLACSP, con caché en disco."""
import gzip
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import requests

URL_PLACSP = "https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom"
URL_AGREGADAS = "https://contrataciondelestado.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom"
UA = "reto-licitaciones/1.0 (datos abiertos PLACSP)"
ATOM = "{http://www.w3.org/2005/Atom}"
TOMBSTONE = "{http://purl.org/atompub/tombstones/1.0}deleted-entry"


def _meta(xml):
    """(url_siguiente, fecha más antigua de la página). Ignora el <updated> del propio feed."""
    root = ET.fromstring(xml)
    fechas = [e.findtext(ATOM + "updated") for e in root.findall(ATOM + "entry")]
    fechas += [b.get("when") for b in root.findall(TOMBSTONE)]
    fechas = [datetime.fromisoformat(f) for f in fechas if f]
    sig = next((l.get("href") for l in root.findall(ATOM + "link") if l.get("rel") == "next"), None)
    return sig, min(fechas, default=None)


def recorrer(url, fuente, hasta, dir_raw, get=requests.get, pausa=1.0, max_paginas=400):
    """Descarga páginas hasta la primera cuya entrada más antigua es anterior a `hasta`."""
    dir_raw = Path(dir_raw)
    dir_raw.mkdir(parents=True, exist_ok=True)
    rutas = []
    for n in range(max_paginas):
        ruta = dir_raw / f"{fuente}_{n:03d}.atom.gz"
        if ruta.exists():
            xml = gzip.decompress(ruta.read_bytes())
        else:
            r = get(url, headers={"User-Agent": UA}, timeout=60)
            r.raise_for_status()
            xml = r.content
            tmp = ruta.with_suffix(".tmp")  # escritura atómica: una descarga cortada no queda como caché válida
            tmp.write_bytes(gzip.compress(xml))
            tmp.replace(ruta)
            time.sleep(pausa)
        rutas.append(ruta)
        url, minimo = _meta(xml)
        if not url or (minimo and minimo < hasta):
            break
    return rutas
