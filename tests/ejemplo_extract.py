# Esquema de data/extract/<slug>.json (Task 6), como dict de ejemplo válido.
EJEMPLO = {
    "expediente": "2026/123",
    "que_piden": "3-4 líneas: objeto y trabajos",
    "cuanto_pagan": {"sin_iva": 50000.0, "con_iva": 60500.0, "duracion": "12 meses", "prorrogas": "1 año más (máx. 2)",
                     "forma_pago": "Mensual, factura electrónica (FACe), 30 días"},
    "baremo": [{"criterio": "Precio", "puntos": "60", "como_se_calcula": "P = 60 × (Oferta mínima / Oferta i)"}],
    "formula_precio": "P = 60 × (Omin / Oi)",
    "baja_temeraria": "Art. 85 RGLCAP: ...",
    "cierre": {"fecha_hora": "05/12/2026 14:00", "donde": "Electrónicamente en PLACSP"},
    "fuentes": {"que_piden": "PPT p.2", "cuanto_pagan": "PCAP p.3", "baremo": "PCAP p.12-13", "cierre": "Anuncio + PCAP p.5"},
    "solvencia": "Económica: ...; técnica: ...",
    "mi_lectura": {"encaje": "alto", "texto": "2-3 frases"},
    "alertas": [],
}
