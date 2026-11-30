import zipfile
from pliegos import tipo_fichero, a_texto, paginas_relevantes, validar_extract, slug, descargar_docs, docs_manuales
from ejemplo_extract import EJEMPLO   # tests/ejemplo_extract.py: el JSON de ejemplo de la Task 6, como dict


def test_tipo_fichero():
    assert [tipo_fichero(b) for b in (b"%PDF-1.7", b"PK\x03\x04", b"<!DOCTYPE html><html>", b"\x00\x01")] == ["pdf", "zip", "html", "bin"]


def test_docx_a_texto(tmp_path):
    p = tmp_path / "p.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   '<w:body><w:p><w:r><w:t>Criterios de adjudicación</w:t></w:r></w:p></w:body></w:document>')
    assert "Criterios de adjudicación" in a_texto(p)


def test_paginas_relevantes():
    r = paginas_relevantes("=== Página 1 ===\nÍndice\n=== Página 2 ===\nCRITERIOS DE ADJUDICACIÓN: precio 60 puntos\n=== Página 3 ===\nModelo de aval")
    assert "=== Página 2 ===" in r and "Página 1" not in r and "Página 3" not in r


def test_slug():
    a = slug({"id": "https://x/1", "expediente": "2026/ETSAE 0287:1"})
    assert a == slug({"id": "https://x/1", "expediente": "2026/ETSAE 0287:1"}) != slug({"id": "https://x/2", "expediente": "2026/ETSAE 0287:1"})
    assert all(c.isalnum() or c in "_-" for c in a)


def test_validar_extract():
    assert validar_extract(EJEMPLO) == []
    malo = {k: v for k, v in EJEMPLO.items() if k != "baremo"} | {"mi_lectura": {"encaje": "altísimo", "texto": "x"}}
    assert {"falta baremo", "encaje inválido: altísimo"} <= set(validar_extract(malo))


def test_anexos_del_pcap_se_descargan_aunque_haya_pcap(tmp_path):
    # Universidad de Sevilla: el PCAP es un modelo genérico y los datos están en "04 ANEXOS PCAP.pdf" (tipo OTRO)
    l = {"docs": [{"tipo": "PCAP", "nombre": "PCAP modelo.pdf", "url": "https://x/1"},
                  {"tipo": "OTRO", "nombre": "04 ANEXOS PCAP.pdf", "url": "https://x/2"},
                  {"tipo": "OTRO", "nombre": "Declaración responsable condiciones.docx", "url": "https://x/3"}]}

    class R:
        content = b"%PDF-1.7"
        def raise_for_status(self): pass

    docs = descargar_docs(l, tmp_path, get=lambda u, **k: R(), pausa=0)
    assert [d["url"] for d in docs] == ["https://x/1", "https://x/2"]


def test_descarga_con_error_no_rompe(tmp_path):
    l = {"docs": [{"tipo": "PCAP", "nombre": "pcap.pdf", "url": "https://x/roto"},
                  {"tipo": "PPT", "nombre": "ppt.pdf", "url": "https://x/ok"}]}

    class R:
        content = b"%PDF-1.7 hola"
        def raise_for_status(self): pass

    def get(url, **kw):
        if url.endswith("roto"):
            raise OSError("timeout")
        return R()

    docs = descargar_docs(l, tmp_path, get=get, pausa=0)
    assert [d["formato"] for d in docs] == ["error", "pdf"] and (tmp_path / "PPT_1.pdf").exists()


def test_docs_manuales(tmp_path):
    # Pliegos aportados por una persona (cola de revisión humana): se recogen si siguen la convención TIPO_n.ext
    (tmp_path / "PCAP_1.pdf").write_bytes(b"%PDF-1.7 x")
    (tmp_path / "PCAP_1.txt").write_text("texto")
    (tmp_path / "PPT_1.pdf").write_bytes(b"%PDF-1.7 y")
    (tmp_path / "notas.pdf").write_bytes(b"%PDF-1.7 z")
    ya = [{"ruta": str(tmp_path / "PPT_1.pdf")}]
    m = docs_manuales(tmp_path, ya)
    assert [(d["tipo"], d["nombre"], d["formato"], d["origen"]) for d in m] == [("PCAP", "PCAP_1.pdf", "pdf", "revisión humana")]
