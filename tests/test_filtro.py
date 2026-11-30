from datetime import date
from filtro import fecha_publicacion, importe_base, es_tic, ultima_version, seleccionar


def lic(**kw):
    b = dict(id="x", fuente="placsp", updated="2026-11-24T10:00:00+01:00", expediente="E1", titulo="Desarrollo de portal web",
             organo="Ayto", enlace="u", estado="PUB", tipo_contrato="2", procedimiento="9", cpv=["72413000"],
             importe_sin_iva=50000.0, importe_con_iva=60500.0, valor_estimado=50000.0, lotes=[], duracion=None,
             prorroga=None, cierre="2026-12-05 14:00", criterios=[], docs=[],
             anuncios=[{"tipo": "DOC_CN", "medio": "Perfil del contratante", "fecha": "2026-11-24"}])
    b.update(kw)
    return b


def CN(medio, f):
    return {"tipo": "DOC_CN", "medio": medio, "fecha": f}


def test_fecha_publicacion():
    P = "Perfil del contratante"
    assert fecha_publicacion(lic(anuncios=[CN("DOUE", "2026-11-20"), CN(P, "2026-11-26"), CN(P, "2026-11-24"),
                                           {"tipo": "DOC_CD", "medio": P, "fecha": "2026-11-23"}])) == date(2026, 11, 24)
    assert fecha_publicacion(lic(anuncios=[CN(P, "2026-11-20"), CN(P, "2026-11-24")])) == date(2026, 11, 20)
    assert fecha_publicacion(lic(anuncios=[CN("PCPCM – Perfil contratante", "2026-11-24")])) == date(2026, 11, 24)
    assert fecha_publicacion(lic(anuncios=[{"tipo": "DOC_PIN", "medio": P, "fecha": "2026-11-24"}])) is None


def test_importe_base():
    assert importe_base(lic()) == (50000.0, "sin_iva")
    assert importe_base(lic(importe_sin_iva=None, valor_estimado=65000.0)) == (65000.0, "valor_estimado")
    assert importe_base(lic(importe_sin_iva=None, valor_estimado=None)) == (50000.0, "con_iva/1.21")
    assert importe_base(lic(importe_sin_iva=None, valor_estimado=None, importe_con_iva=None)) == (None, "sin_importe")


def test_importe_cero_es_sin_importe():
    # Acuerdos marco y concesiones publican 0,00 €: no es un importe < 70k
    assert importe_base(lic(importe_sin_iva=0.0, valor_estimado=0.0, importe_con_iva=0.0)) == (None, "sin_importe")
    assert importe_base(lic(importe_sin_iva=0.0, valor_estimado=50000.0)) == (50000.0, "valor_estimado")


def test_es_tic():
    assert es_tic(lic(cpv=["72413000"])) == "CPV 72413000"
    assert es_tic(lic(cpv=["79340000"], titulo="Mantenimiento de la Aplicación de gestión")) == "palabra: aplicacion"
    assert es_tic(lic(cpv=["79340000"], titulo="Chatbot con IA para atención ciudadana")) is not None
    assert es_tic(lic(cpv=["32000000"], titulo="Suministro de equipos para la Mediateca")) is None
    assert es_tic(lic(cpv=["43000000"], titulo="Alquiler de plataforma elevadora")) is None


def test_es_tic_plurales_y_lenguas_cooficiales():
    t = lambda titulo: es_tic(lic(cpv=["79340000"], titulo=titulo))
    assert t("Dinamización digital de las webs y redes sociales") == "palabra: webs"
    assert t("Manteniment de l'aplicació de gestió tributària") == "palabra: aplicacio"
    assert t("Subscripció de llicències del programari BIMcollab") == "palabra: programari"
    assert t("Assistent basat en intel·ligència artificial generativa") is not None
    assert t("Suministro de una plataforma para la gestión de clubs de lectura virtuales") is not None
    assert t("Comunicación y gestión del entorno digital del Mobility Lab") is not None
    assert t("Licencia de uso común especial del dominio público para la barra-bar de la Carpa") is None


def test_ultima_version_y_borrados():
    v1, v2 = lic(id="a", updated="2026-11-24T09:00:00+01:00"), lic(id="a", updated="2026-11-26T09:00:00+01:00", estado="EV")
    vivas, elim = ultima_version([v2, v1, lic(id="b")], [{"id": "b", "cuando": "2026-11-27T10:00:00+01:00"}])
    assert vivas["a"]["estado"] == "EV" and "b" not in vivas and "b" in elim


def test_seleccionar():
    r = seleccionar({
        "ok": lic(id="ok"),
        "iva": lic(id="iva", importe_sin_iva=60000.0, importe_con_iva=72600.0),
        "caro": lic(id="caro", importe_sin_iva=90000.0,
                    lotes=[{"id": "1", "titulo": "Lote web", "importe_sin_iva": 30000.0, "cpv": ["72413000"]}]),
        "otro_dia": lic(id="otro_dia", anuncios=[CN("Perfil del contratante", "2026-11-25")]),
        "no_tic": lic(id="no_tic", cpv=["45000000"], titulo="Obras de pavimentación"),
    })
    assert r["embudo"] == {"entradas_vivas": 5, "publicadas_dia": 4, "tic": 3, "bajo_limite": 2, "frontera": 1}
    assert {c["id"] for c in r["candidatas"]} == {"ok", "iva"}
    assert "con IVA ≥ 70.000 €" in next(c for c in r["candidatas"] if c["id"] == "iva")["avisos"]
    assert r["frontera"][0]["id"] == "caro" and "lote" in r["frontera"][0]["motivo_frontera"]


def test_aviso_iva_mal_rotulado():
    # Galicia: el feed da 29.040 € como "sin IVA", pero es el valor estimado (24.000) × 1,21
    av = seleccionar({"g": lic(id="g", importe_sin_iva=29040.0, valor_estimado=24000.0, importe_con_iva=None)})["candidatas"][0]["avisos"]
    assert any("parece incluir el IVA" in a for a in av)
    assert not any("IVA" in a for a in seleccionar({"ok": lic(id="ok")})["candidatas"][0]["avisos"])


def test_excluidas_con_motivo():
    # Toda exclusión del día deja rastro: TIC por importe y anuncios previos TIC
    r = seleccionar({
        "caro": lic(id="caro", importe_sin_iva=90000.0),
        "previo": lic(id="previo", estado="PRE",
                      anuncios=[{"tipo": "DOC_PIN", "medio": "Perfil del contratante", "fecha": "2026-11-24"}]),
    })
    motivos = {d["id"]: d["motivo_exclusion"] for d in r["excluidas"]}
    assert "90.000,00 €" in motivos["caro"] and "anuncio previo" in motivos["previo"]
    assert not r["candidatas"] and not r["frontera"]


def test_frontera_solo_pliegos_del_dia():
    # Procedimiento restringido en evaluación: sin DOC_CN, pero los pliegos se publican el día → frontera, no candidata
    sin_cn = lic(id="r", estado="EV", procedimiento="2",
                 anuncios=[{"tipo": "DOC_CD", "medio": "Perfil del contratante", "fecha": "2026-11-24"}])
    r = seleccionar({"r": sin_cn})
    assert r["embudo"]["publicadas_dia"] == 0 and r["embudo"]["frontera"] == 1 and not r["candidatas"]
    assert "sin anuncio de licitación" in r["frontera"][0]["motivo_frontera"]
