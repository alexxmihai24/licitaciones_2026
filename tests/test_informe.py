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
         "excluidas": [{**FICHA, "id": "https://x/5", "expediente": "2026/555",
                        "motivo_exclusion": "importe base 90.000,00 € sin IVA ≥ 70.000 €"}],
         "notas": {"nota": "Hola equipo.", "top": [{"slug": "E1-abc123", "porque": "Encaja de lleno."}]}}
GALICIA = {**SIN_PLIEGO, "id": "https://x/6", "slug": "G-1", "expediente": "PcPG/1", "docs": [], "importe_sin_iva": 29040.0,
           "importe_base": 29040.0, "valor_estimado": 24000.0, "cierre": "2026-11-30 14:00",
           "avisos": ["el importe «sin IVA» del feed (29.040,00 €) parece incluir el IVA: es el valor estimado × 1,21"]}


def test_excel_hojas_y_filas(tmp_path):
    p = tmp_path / "x.xlsx"
    excel(DATOS, p)
    wb = load_workbook(p)
    assert wb.sheetnames == ["Licitaciones", "Baremos", "Frontera", "Método"]
    assert wb["Licitaciones"].max_row == 1 + len(DATOS["licitaciones"])
    assert wb["Baremos"].max_row == 1 + sum(len((l["extract"] or {}).get("baremo") or []) for l in DATOS["licitaciones"])
    assert wb["Frontera"].max_row == 1 + len(DATOS["frontera"]) + len(DATOS["fuera"]) + len(DATOS["excluidas"])


def test_html_fichas_y_escapado(tmp_path):
    p = tmp_path / "i.html"
    html(DATOS, p)
    t = p.read_text(encoding="utf-8")
    assert all(e in t for e in ("2026/123", "2026/456", "2026/789", "2026/999", "2026/555"))
    assert 'id="E1-abc123"' in t and 'href="#E1-abc123"' in t
    assert "<script>alert" not in t
    assert not re.search(r"\bNone\b|\bnan\b", t)


def test_procedimiento_fuera_de_la_lista_oficial():
    from informe import _proc
    assert _proc({"procedimiento": "77"}) == "código 77 (no figura en la lista oficial)"
    assert "159.6" in _proc({"procedimiento": "14"})  # los 4 pliegos con código 14 citan el art. 159.6 LCSP
    assert _proc({"procedimiento": "9"}) == "Abierto simplificado"


def test_sin_pliego_con_iva_mal_rotulado(tmp_path):
    datos = {**DATOS, "licitaciones": [GALICIA], "notas": {**DATOS["notas"], "sin_pliego": {"G-1": "Nota Galicia."}}}
    html(datos, tmp_path / "i.html")
    t = (tmp_path / "i.html").read_text(encoding="utf-8")
    assert "24.000,00 €" in t and "Nota Galicia." in t
    excel(datos, tmp_path / "x.xlsx")
    ws = load_workbook(tmp_path / "x.xlsx")["Licitaciones"]
    cab = [c.value for c in ws[1]]
    fila = {k: v for k, v in zip(cab, [c.value for c in ws[2]])}
    assert fila["Importe sin IVA"] == 24000.0
    assert "Nota Galicia." in fila["Alertas"] and "parece incluir el IVA" in fila["Alertas"]


def test_plazo_en_singular_y_metodo_honesto(tmp_path):
    datos = {**DATOS, "licitaciones": [GALICIA]}  # generado 29/11, cierra el 30/11
    html(datos, tmp_path / "i.html")
    t = (tmp_path / "i.html").read_text(encoding="utf-8")
    assert "(en 1 día)" in t and "1 días" not in t
    assert "revisé a mano" not in t.lower() and "comprobación a mano" not in t.lower()


def test_cola_de_revision_humana(tmp_path):
    datos = {**DATOS, "licitaciones": [GALICIA],
             "revision_humana": {"G-1": {"estado": "pendiente", "documentos": [],
                                         "motivo": "La plataforma no ofrece canal automatizado para los pliegos."}},
             "autonomicas": {"G-1": {"fuente": "RSS oficial de la Plataforma de Contratos Públicos de Galicia",
                                     "procedimiento": "Aberto simplificado abreviado", "publicacion": "24-11-2026 13:25",
                                     "cierre": "11-12-2026 14:00", "importe": "29.040,00 €"}}}
    html(datos, tmp_path / "i.html")
    t = (tmp_path / "i.html").read_text(encoding="utf-8")
    assert "Cola de revisión humana" in t and "pendiente" in t and "PcPG/1" in t
    assert "Aberto simplificado abreviado" in t and "RSS oficial" in t
