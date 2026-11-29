from datetime import datetime, timezone, timedelta
from feeds import recorrer
CET = timezone(timedelta(hours=1))
HASTA = datetime(2026, 11, 23, tzinfo=CET)


def pagina(upds, nxt=None):
    link = f'<link href="{nxt}" rel="next"/>' if nxt else ""
    ents = "".join(f"<entry><id>{u}</id><updated>{u}</updated></entry>" for u in upds)
    return f'<feed xmlns="http://www.w3.org/2005/Atom"><updated>2026-11-29T00:00:00+01:00</updated>{link}{ents}</feed>'.encode()


PAGS = {"u1": pagina(["2026-11-25T10:00:00+01:00", "2026-11-24T09:00:00+01:00"], "u2"),
        "u2": pagina(["2026-11-23T08:00:00+01:00", "2026-11-22T23:00:00+01:00"], "u3"),
        "u3": pagina(["2026-11-21T00:00:00+01:00"])}


class R:
    def __init__(self, b): self.content = b
    def raise_for_status(self): pass


def test_para_en_la_primera_pagina_que_cruza(tmp_path):
    pedidas = []
    def get(url, **kw): pedidas.append(url); return R(PAGS[url])
    rutas = recorrer("u1", "placsp", HASTA, tmp_path, get=get, pausa=0)
    assert [p.name for p in rutas] == ["placsp_000.atom.gz", "placsp_001.atom.gz"] and pedidas == ["u1", "u2"]


def test_reanuda_desde_cache(tmp_path):
    recorrer("u1", "placsp", HASTA, tmp_path, get=lambda u, **k: R(PAGS[u]), pausa=0)
    def roto(u, **k): raise AssertionError("no debe pedir nada")
    assert len(recorrer("u1", "placsp", HASTA, tmp_path, get=roto, pausa=0)) == 2
