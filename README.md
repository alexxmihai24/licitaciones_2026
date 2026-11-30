# Licitaciones de web, software e IA del 24/11/2026

Reto técnico del proceso de selección **FDE de licitaciones** de Impulsax. El objetivo es encontrar todas las licitaciones publicadas en España el 24 de noviembre de 2026 relacionadas con desarrollo web, software e inteligencia artificial, por debajo de 70.000 €. De cada una se extraen de los pliegos estos 4 bloques:
- qué piden
- cuánto pagan
- baremo, con la fórmula del precio y la baja temeraria
- cierre

**Resultado:**
- **Mini web:** https://alexxmihai24.github.io/licitaciones_2026/ (el código está en [`web/index.html`](web/index.html)).
- [`out/licitaciones_2026-11-24.xlsx`](out/licitaciones_2026-11-24.xlsx): Excel con las hojas Licitaciones, Baremos, Frontera y Método.
- [`out/informe_licitaciones_2026-11-24.pdf`](out/informe_licitaciones_2026-11-24.pdf): la misma web en PDF.

## El embudo

| Paso | Cuántas |
|---|---|
| Entradas leídas en los feeds oficiales (22–29/11) | 20.044 |
| Licitaciones distintas, en su última versión | 17.973 |
| Con anuncio de licitación publicado el 24/11 | 575 (414 PLACSP + 161 plataformas autonómicas) |
| De web, software o IA (por CPV o por título) | 43 |
| Por debajo de 70.000 € sin IVA | 19 |
| Tras el triaje (2 núcleo, 15 periféricas) | 17, más 2 descartadas y 2 casos frontera |
| Excluidas con motivo (para contrastar) | 25: 23 TIC de 70.000 € o más y 2 anuncios previos |

## Tiempo

Lo que pedía el reto (la lista y los 4 bloques) estuvo listo en unos 70 minutos de trabajo efectivo. El resto se dedicó a convertirlo en un sistema, con revisión independiente y una solución para Galicia. **Con el sistema montado, un día nuevo cuesta unos 12–15 minutos**, de los que una persona pone 5–10.

## Cómo se ejecuta

Requisitos:
- Python 3.11 con `requests`, `openpyxl` y `pytest`.
- `pdftotext` (poppler o xpdf).
- Microsoft Edge, solo para generar el PDF.

```bash
python pipeline.py descargar     # recorre los feeds ATOM oficiales hasta el 23/11 (caché en data/raw)
python pipeline.py seleccionar   # fecha + tema + importe → data/seleccion.json y data/candidatas.md
#   triaje con Claude Code       → data/triaje.json (grupo y motivo de cada candidata)
python pipeline.py autonomicas   # completa las licitaciones gallegas con el RSS oficial de su plataforma
python pipeline.py pliegos       # descarga PCAP/PPT desde los enlaces del feed y saca el texto por página;
#                                  lo que no tiene canal automatizado va a data/revision_humana.json
#   extracción con subagentes    → data/extract/<slug>.json
python pipeline.py validar       # comprueba el esquema de cada ficha
python pipeline.py informe       # Excel + web + PDF
python -m pytest -q              # 22 tests
```

## Cómo está hecho

| Fichero | Qué hace |
|---|---|
| `feeds.py` | Recorre la cadena `rel="next"` de los feeds ATOM de PLACSP, con caché y parada por fecha |
| `codice.py` | Convierte cada entrada CODICE en un dict: expediente, órgano, importes, CPV, lotes, cierre, criterios, documentos, anuncios |
| `filtro.py` | Reglas de selección: fecha del anuncio, importe, tema (CPV y palabras clave en castellano, catalán y gallego) y frontera |
| `pliegos.py` | Descarga de pliegos, texto por página, páginas relevantes, documentos aportados por una persona y validación del JSON |
| `galicia.py` | Conector con el canal oficial de la plataforma gallega: sus RSS de suscripción |
| `informe.py` + `plantilla.html` | Excel, mini web y PDF |

## Decisiones

- **Fuente oficial, sin scraping.** El robots.txt de PLACSP dice `Disallow: /` para el portal. Por eso uso sus **feeds de datos abiertos** y los documentos que el propio feed enlaza, a una petición por segundo y con un User-Agent identificable. Por el art. 347 de la LCSP, toda licitación española llega a PLACSP, directa o agregada desde las plataformas autonómicas, así que con dos feeds se cubre España. TED no aplica: por debajo de 70.000 € no se alcanza el umbral europeo.
- **Fecha:** cuenta el anuncio de licitación (DOC_CN) publicado en el perfil del contratante. Si una licitación se rectificó después, manda la primera fecha.
- **Importe:** presupuesto base de licitación sin IVA. Hay un aviso cuando con IVA o por valor estimado se pasa de 70.000 €.
- **Tema:** CPV 72 o 48, o palabras clave en el título. Después, Claude Code clasifica cada candidata en tres grupos (núcleo, periférica y fuera) con su motivo, en `data/triaje.json`.
- **Pliegos:** cada dato lleva su página. Si no está en el pliego, se escribe «No consta» en lugar de inventarlo. Se contrastó una muestra de 3 fichas con el texto del pliego.
- **Exclusiones con motivo:** las TIC del día de 70.000 € o más y los anuncios previos aparecen en «Lo que quedó fuera», para que se puedan contrastar.

## Límites conocidos

- **Galicia (AMTEGA):** su plataforma no ofrece un canal automatizado para los pliegos y su robots.txt no permite rastrear las fichas. Los datos salen de su RSS oficial y los pliegos van a la **cola de revisión humana** (en esta tirada, resuelta: 1 de 17). Hay preparada una petición de canal de reutilización.
- **Cierre:** casi ningún pliego da la fecha, solo un plazo. La fecha y la hora salen del anuncio oficial.
- **Filtro:** mira el CPV y el título. Una licitación con un CPV ajeno y un título genérico podría escaparse. Se auditaron con Claude Code los 42 títulos dudosos del día.
- **Procedimiento 14:** no figura en la lista oficial de códigos (2.07). Los cuatro pliegos que lo usan citan el art. 159.6 LCSP (abierto simplificado abreviado).

## Siguiente paso

Ejecución diaria, plataformas autonómicas y SaaS: pendiente.
