"""Reto licitaciones 24/11/2026. Uso: python pipeline.py {descargar|seleccionar}"""
import argparse
import gzip
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import codice
import feeds
import filtro

DATA = Path("data")
RAW = DATA / "raw"
HASTA = datetime(2026, 11, 23, tzinfo=timezone(timedelta(hours=1)))
FUENTES = (("placsp", feeds.URL_PLACSP), ("agregadas", feeds.URL_AGREGADAS))


def _eur(x):
    return "No consta" if x is None else f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _guardar(nombre, obj):
    (DATA / nombre).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _leer(nombre):
    return json.loads((DATA / nombre).read_text(encoding="utf-8"))


def descargar(_):
    for fuente, url in FUENTES:
        rutas = feeds.recorrer(url, fuente, HASTA, RAW)
        _, minimo = feeds._meta(gzip.decompress(rutas[-1].read_bytes()))
        print(f"{fuente}: {len(rutas)} páginas, entrada más antigua {minimo}")


def seleccionar(_):
    lics, borrados = [], []
    for ruta in sorted(RAW.glob("*.atom.gz")):
        l, b, _ = codice.leer_pagina(gzip.decompress(ruta.read_bytes()), ruta.name.split("_")[0])
        lics += l
        borrados += b
    vivas, eliminadas = filtro.ultima_version(lics, borrados)
    r = filtro.seleccionar(vivas)
    # Retiradas del feed después de publicarse: no se pierden, van a frontera con su motivo.
    ret = filtro.seleccionar(eliminadas)
    for d in ret["candidatas"] + ret["frontera"]:
        d["motivo_frontera"] = "retirada del feed después de publicarse (tombstone)"
        r["frontera"].append(d)
    r["embudo"]["retiradas_tic"] = len(ret["candidatas"]) + len(ret["frontera"])
    r["eliminadas"] = len(eliminadas)
    r["generado"] = datetime.now().isoformat(timespec="seconds")
    _guardar("seleccion.json", r)
    filas = ["| n | expediente | título | órgano | CPV | importe base | motivo | avisos |", "|---|---|---|---|---|---|---|---|"]
    for n, c in enumerate(r["candidatas"], 1):
        filas.append(f"| {n} | {c['expediente']} | {c['titulo']} | {c['organo']} | {' '.join(c['cpv'][:3])} | "
                     f"{_eur(c['importe_base'])} | {c['motivo_tic']} | {'; '.join(c['avisos'])} |")
    (DATA / "candidatas.md").write_text("\n".join(filas) + "\n", encoding="utf-8")
    print(json.dumps(r["embudo"], ensure_ascii=False), f"| entradas leídas {len(lics)}, eliminadas {len(eliminadas)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre, fn in (("descargar", descargar), ("seleccionar", seleccionar)):
        sub.add_parser(nombre).set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)
