"""Reto licitaciones 24/11/2026.
Uso: python pipeline.py {descargar|seleccionar|autonomicas|pliegos|validar [slug...]|informe}"""
import argparse
import gzip
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

import codice
import feeds
import filtro
import galicia
from pliegos import a_texto, descargar_docs, docs_manuales, paginas_relevantes, slug, validar_extract

DATA = Path("data")
RAW = DATA / "raw"
DOCS = DATA / "docs"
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
    r["embudo"]["entradas_leidas"] = len(lics)
    r["eliminadas"] = len(eliminadas)
    r["generado"] = datetime.now().isoformat(timespec="seconds")
    _guardar("seleccion.json", r)
    filas = ["| n | expediente | título | órgano | CPV | importe base | motivo | avisos |", "|---|---|---|---|---|---|---|---|"]
    for n, c in enumerate(r["candidatas"], 1):
        filas.append(f"| {n} | {c['expediente']} | {c['titulo']} | {c['organo']} | {' '.join(c['cpv'][:3])} | "
                     f"{_eur(c['importe_base'])} | {c['motivo_tic']} | {'; '.join(c['avisos'])} |")
    (DATA / "candidatas.md").write_text("\n".join(filas) + "\n", encoding="utf-8")
    print(json.dumps(r["embudo"], ensure_ascii=False), f"| entradas leídas {len(lics)}, eliminadas {len(eliminadas)}")


def _seleccionadas():
    """Candidatas que el triaje deja dentro (núcleo y periférico), con su grupo."""
    sel, tri = _leer("seleccion.json"), _leer("triaje.json")
    faltan = [c["expediente"] for c in sel["candidatas"] if c["id"] not in tri]
    if faltan:
        raise SystemExit(f"Faltan en triaje.json: {faltan}")
    return [{**c, "grupo": tri[c["id"]]["grupo"], "motivo_grupo": tri[c["id"]]["motivo"]}
            for c in sel["candidatas"] if tri[c["id"]]["grupo"] != "fuera"]


def autonomicas(_):
    """Completa las licitaciones gallegas con el RSS oficial de su plataforma (canal publicado para suscribirse)."""
    ruta = RAW / "galicia_ultimas-publicacions.rss"
    if not ruta.exists():
        r = requests.get(galicia.URL_RSS, headers={"User-Agent": feeds.UA}, timeout=60)
        r.raise_for_status()
        ruta.write_bytes(r.content)
    rss = galicia.leer_rss(ruta.read_bytes())
    out = {}
    for c in _seleccionadas():
        n = galicia.id_galicia(c.get("enlace"))
        if n:
            if n in rss:
                out[slug(c)] = {"fuente": galicia.FUENTE, **rss[n]}
            else:
                print(f"{c['expediente']}: no aparece en el RSS de Galicia (puede haber rotado)")
    _guardar("autonomicas.json", out)
    print(f"Galicia: {len(rss)} licitaciones en el RSS oficial; {len(out)} de las nuestras completadas")


def pliegos(_):
    revision = {}
    for c in _seleccionadas():
        d = DOCS / slug(c)
        d.mkdir(parents=True, exist_ok=True)
        (d / "feed.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        docs = descargar_docs(c, d)
        if not any(x.get("ruta") for x in docs):  # sin canal automatizado: cola de revisión humana
            manuales = docs_manuales(d, docs)
            motivo = (galicia.MOTIVO_SIN_PLIEGOS if galicia.id_galicia(c.get("enlace"))
                      else "El feed oficial no enlaza los pliegos o no se pudieron descargar.")
            revision[slug(c)] = {"estado": "resuelta" if manuales else "pendiente", "motivo": motivo,
                                 "documentos": [m["nombre"] for m in manuales], "enlace": c.get("enlace")}
            docs += manuales
        partes, total = [], 0
        for doc in docs:
            if not doc["ruta"]:
                continue
            txt = a_texto(doc["ruta"])
            Path(doc["ruta"]).with_suffix(".txt").write_text(txt, encoding="utf-8")
            total += len(txt)
            partes.append(f"##### {doc['tipo']} · {doc['nombre']} ({Path(doc['ruta']).name}) #####\n{paginas_relevantes(txt)}")
        (d / "relevante.txt").write_text("\n\n".join(partes), encoding="utf-8")
        marcas = (["ESCANEADO?"] if total < 1000 else []) + ([] if any(x["tipo"] == "PCAP" for x in docs) else ["SIN PCAP"])
        print(f"{slug(c)} | {len(docs)} docs | {','.join(x['formato'] for x in docs)} | {total} car. | {' '.join(marcas)}")
    _guardar("revision_humana.json", revision)
    for s, r in revision.items():
        print(f"Revisión humana: {s} -> {r['estado']} ({r['enlace']})")


def validar(a):
    errores = 0
    for c in _seleccionadas():
        s = slug(c)
        if a.slugs and s not in a.slugs:
            continue
        ruta = DATA / "extract" / f"{s}.json"
        probs = validar_extract(json.loads(ruta.read_text(encoding="utf-8"))) if ruta.exists() else ["sin JSON"]
        errores += len(probs)
        if probs:
            print(f"{s}: {'; '.join(probs)}")
    print(f"{errores} errores")
    raise SystemExit(1 if errores else 0)


def generar_informe(_):
    import informe
    datos = informe.cargar(DATA)
    Path("out").mkdir(exist_ok=True)
    Path("web").mkdir(exist_ok=True)
    informe.excel(datos, Path("out/licitaciones_2026-11-24.xlsx"))
    informe.html(datos, Path("web/index.html"))
    informe.pdf(Path("web/index.html"), Path("out/informe_licitaciones_2026-11-24.pdf"))
    sin = [f["expediente"] for f in datos["licitaciones"] if not f["extract"]]
    raros = sorted({f.get("procedimiento") for f in datos["licitaciones"]} - set(informe.PROCEDIMIENTOS) - {None})
    if raros:
        print(f"Códigos de procedimiento fuera de la lista oficial: {raros}")
    print(f"{len(datos['licitaciones'])} fichas ({len(sin)} sin extracción: {sin}) -> out/*.xlsx, web/index.html, out/*.pdf")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre, fn in (("descargar", descargar), ("seleccionar", seleccionar), ("autonomicas", autonomicas),
                       ("pliegos", pliegos), ("informe", generar_informe)):
        sub.add_parser(nombre).set_defaults(fn=fn)
    v = sub.add_parser("validar")
    v.add_argument("slugs", nargs="*")
    v.set_defaults(fn=validar)
    a = ap.parse_args()
    a.fn(a)
