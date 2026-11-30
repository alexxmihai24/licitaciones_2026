from pathlib import Path
from galicia import leer_rss, id_galicia
FX = Path(__file__).parent / "fixtures"


def test_leer_rss_oficial():
    d = leer_rss((FX / "galicia_rss_mini.xml").read_bytes())
    assert len(d) == 2
    g = d["829652"]
    assert g["titulo"].startswith("AMT-2027-0009") and "ID:" not in g["titulo"]
    assert g["organo"].startswith("Axencia para a Modernización")
    assert (g["procedimiento"], g["tipo_contrato"]) == ("Aberto simplificado abreviado", "Subministracións")
    assert g["importe"] == "29.040,00 €"
    assert (g["publicacion"], g["cierre"]) == ("24-11-2026 13:25", "11-12-2026 14:00")
    assert g["enlace"].endswith("licitacion?N=829652")


def test_id_galicia():
    assert id_galicia("https://www.contratosdegalicia.gal/licitacion?N=829652") == "829652"
    assert id_galicia("https://www.contratosdegalicia.gal//licitacion?N=829652") == "829652"
    assert id_galicia("https://contrataciondelestado.es/wps/poc?uri=x") is None
