from pathlib import Path
from codice import leer_pagina
FX = Path(__file__).parent / "fixtures"


def test_placsp_campos_basicos():
    lic, _, sig = leer_pagina((FX / "placsp_mini.atom").read_bytes(), "placsp")
    assert sig.endswith("licitacionesPerfilesContratanteCompleto3_20261128_200244.atom")
    l = next(x for x in lic if x["expediente"] == "2026/ETSAE0287/00001366E")
    assert (l["fuente"], l["estado"], l["procedimiento"]) == ("placsp", "PUB", "9")
    assert l["organo"].startswith("Jefatura de Asuntos Econ")
    assert (l["importe_sin_iva"], l["importe_con_iva"], l["valor_estimado"]) == (76923.08, 80000.0, 76923.08)
    assert l["cpv"] == ["77340000"] and l["cierre"] == "2026-12-15 09:00"
    assert l["docs"][0]["tipo"] == "PCAP" and l["docs"][0]["nombre"] == "PCAP Servicios TIPO PAS 1366.pdf"
    assert l["docs"][0]["url"].startswith("https://contrataciondelestado.es/FileSystem/servlet/GetDocumentByIdServlet")
    assert {"tipo": "DOC_CD", "medio": "Perfil del contratante", "fecha": "2026-11-29"} in l["anuncios"]
    assert l["enlace"].startswith("https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion")


def test_placsp_lotes():
    lic, _, _ = leer_pagina((FX / "placsp_mini.atom").read_bytes(), "placsp")
    l = next(x for x in lic if x["lotes"])
    assert len(l["lotes"]) >= 2 and all(isinstance(lo["importe_sin_iva"], float) for lo in l["lotes"])
    assert {c for lo in l["lotes"] for c in lo["cpv"]} <= set(l["cpv"])


def test_agregadas_sin_total_y_borrado():
    lic, borr, _ = leer_pagina((FX / "agregadas_mini.atom").read_bytes(), "agregadas")
    l = next(x for x in lic if x["importe_sin_iva"] == 45927.12)
    assert l["importe_con_iva"] is None and "45212350" in l["cpv"]
    assert l["enlace"].startswith("https://contractaciopublica.cat/ca/detall-publicacio/")
    assert borr and borr[0]["id"] and borr[0]["cuando"].startswith("2026-")
