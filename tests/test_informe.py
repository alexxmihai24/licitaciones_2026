import re
from openpyxl import load_workbook
from informe import excel, html
from ejemplo_extract import EJEMPLO

FICHA = {"id": "https://x/1", "slug": "E1-abc123", "expediente": "2026/123", "titulo": "<script>alert(1)</script> portal",
         "organo": "Ayuntamiento de Prueba", "enlace": "https://contrataciondelestado.es/x", "fuente": "placsp",
         "cpv": ["72413000"], "procedimiento": "9", "tipo_contrato": "2", "importe_sin_iva": 50000.0,
         "importe_con_iva": 60500.0, "valor_estimado": 50000.0, "importe_base": 50000.0, "cierre": "2026-12-09 23:59",
         "avisos": [], "motivo_tic": "CPV 72413000", "grupo": "nucleo", "motivo_grupo": "Desarrollo web", "extract": EJEMPLO}
SIN_PLIEGO = {**FICHA, "id": "https://x/2", "slug": "E2-def456", "expediente": "2026/456", "titulo": "Licencias",
              "grupo": "periferico", "extract": None, "importe_con_iva": None}
DATOS = {"generado": "2026-11-29T22:00:00",
         "embudo": {"entradas_leidas": 20044, "entradas_vivas": 17973, "publicadas_dia": 575, "tic": 43,
                    "bajo_limite": 19, "frontera": 2, "retiradas_tic": 0},
         "licitaciones": [FICHA, SIN_PLIEGO],
         "frontera": [{**FICHA, "id": "https://x/3", "expediente": "2026/789", "motivo_frontera": "lote(s) < 70.000 €: Lote 1"}],
         "fuera": [{**FICHA, "id": "https://x/4", "expediente": "2026/999", "titulo": "Megafonía", "motivo_grupo": "Audiovisual"}],
         "notas": {"nota": "Hola equipo.", "top": [{"slug": "E1-abc123", "porque": "Encaja de lleno."}]}}


def test_excel_hojas_y_filas(tmp_path):
    p = tmp_path / "x.xlsx"
    excel(DATOS, p)
    wb = load_workbook(p)
    assert wb.sheetnames == ["Licitaciones", "Baremos", "Frontera", "Método"]
    assert wb["Licitaciones"].max_row == 1 + len(DATOS["licitaciones"])
    assert wb["Baremos"].max_row == 1 + sum(len((l["extract"] or {}).get("baremo") or []) for l in DATOS["licitaciones"])
    assert wb["Frontera"].max_row == 1 + len(DATOS["frontera"]) + len(DATOS["fuera"])


def test_html_fichas_y_escapado(tmp_path):
    p = tmp_path / "i.html"
    html(DATOS, p)
    t = p.read_text(encoding="utf-8")
    assert all(e in t for e in ("2026/123", "2026/456", "2026/789", "2026/999"))
    assert 'id="E1-abc123"' in t and 'href="#E1-abc123"' in t
    assert "<script>alert" not in t
    assert not re.search(r"\bNone\b|\bnan\b", t)
