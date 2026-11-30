# Radar de licitaciones TIC · 24/11/2026

Reto técnico del proceso de selección **FDE de licitaciones** de Impulsax. El objetivo es localizar todas las licitaciones publicadas en España el 24 de noviembre de 2026 de desarrollo web, software e inteligencia artificial por debajo de 70.000 €, y sacar de sus pliegos cuatro bloques:

- **Qué piden.**
- **Cuánto pagan:** sin IVA y con IVA, duración, prórrogas y forma de pago.
- **Baremo:** criterio, puntos y cómo se calcula, con la fórmula del precio y la baja temeraria.
- **Cierre:** fecha, hora y dónde se presenta.

## Resultado

| | |
|---|---|
| **Informe web** | https://alexxmihai24.github.io/licitaciones_2026/ |
| **Excel** | [`out/licitaciones_2026-11-24.xlsx`](out/licitaciones_2026-11-24.xlsx), con las hojas Licitaciones, Baremos, Frontera y Método |
| **PDF** | [`out/informe_licitaciones_2026-11-24.pdf`](out/informe_licitaciones_2026-11-24.pdf), el informe web listo para imprimir |
| **Especificación** | [`SPEC.md`](SPEC.md): objetivo, alcance, stack, estructura, reglas y pasos |

Son **17 licitaciones**, todas con los cuatro bloques sacados del pliego y la página de la que sale cada dato. 2 son de núcleo (desarrollo, web o IA) y 15 periféricas (licencias, SaaS o soporte). El informe señala las tres que tienen sentido para Impulsax y explica por qué.

## El embudo

| Paso | Cuántas |
|---|---|
| Entradas leídas en los feeds oficiales (22–29/11) | 20.044 |
| Licitaciones distintas, en su última versión | 17.973 |
| Con anuncio de licitación publicado el 24/11 | 575 (414 PLACSP + 161 plataformas autonómicas) |
| De web, software o IA (por CPV o por título) | 43 |
| Por debajo de 70.000 € sin IVA | 19 |
| Tras el triaje | 17, más 2 descartadas y 2 casos frontera |
| Excluidas con su motivo, para contrastar | 25: 23 TIC de 70.000 € o más y 2 anuncios previos |

## Cómo funciona

```mermaid
flowchart LR
  A["Feeds ATOM oficiales<br/>PLACSP + agregadas"] --> B["Última versión<br/>de cada licitación"]
  B --> C["Anuncio de licitación<br/>del 24/11"]
  C --> D["Web, software o IA<br/>CPV + palabras clave"]
  D --> E["Menos de 70.000 €<br/>sin IVA"]
  E --> F["Triaje"]
  F --> G["Pliegos PCAP y PPT<br/>texto por página"]
  G --> H["Extracción validada<br/>4 bloques + página"]
  H --> I["Excel, web y PDF"]
  G -. "sin canal automatizado" .-> R["Cola de revisión humana"]
```

- **Fuente oficial, sin scraping.** El robots.txt de PLACSP dice `Disallow: /` para el portal. Por eso se usan sus **feeds de datos abiertos** y los documentos que el propio feed enlaza, a una petición por segundo y con un User-Agent identificable. Por el art. 347 de la LCSP, toda licitación española llega a PLACSP, directa o agregada desde las plataformas autonómicas, así que con dos feeds se cubre España. TED no aplica: por debajo de 70.000 € no se alcanza el umbral europeo.
- **Fecha.** Cuenta el anuncio de licitación (DOC_CN) publicado en el perfil del contratante. Si una licitación se rectificó después, manda la primera fecha.
- **Importe.** Presupuesto base de licitación sin IVA. Hay un aviso cuando con IVA o por valor estimado se pasa de 70.000 €, y otro cuando el «sin IVA» del feed parece llevar el IVA dentro.
- **Tema.** CPV 72 o 48, o palabras clave en el título en castellano, catalán y gallego. Después, Claude Code clasifica cada candidata en núcleo, periférica o fuera, con su motivo (`data/triaje.json`).
- **Pliegos.** Cada dato lleva su página. Si un dato no está en el pliego, se escribe «No consta» en lugar de deducirlo. Un validador comprueba el esquema de cada ficha y se contrastó una muestra con el pliego original.
- **Exclusiones con motivo.** Las TIC del día de 70.000 € o más y los anuncios previos aparecen en «Lo que quedó fuera», para poder contrastarlas.

## Ejecutarlo

Requisitos: Python 3.11 o superior, `pdftotext` (poppler o xpdf) y Microsoft Edge, este último solo para generar el PDF.

```bash
pip install -r requirements.txt
python pipeline.py descargar     # recorre los feeds ATOM oficiales hasta el 23/11 (caché en data/raw)
python pipeline.py seleccionar   # fecha + tema + importe → data/seleccion.json y data/candidatas.md
#   triaje con Claude Code       → data/triaje.json (grupo y motivo de cada candidata)
python pipeline.py autonomicas   # completa las licitaciones gallegas con el RSS oficial de su plataforma
python pipeline.py pliegos       # descarga PCAP/PPT desde los enlaces del feed y saca el texto por página;
#                                  lo que no tiene canal automatizado va a data/revision_humana.json
#   extracción con Claude Code   → data/extract/<slug>.json (cada dato con su página)
python pipeline.py validar       # comprueba el esquema de cada ficha
python pipeline.py informe       # Excel + web + PDF
python -m pytest -q              # 31 tests
```

## Estructura

| Fichero | Qué hace |
|---|---|
| `pipeline.py` | Orquestador, con un subcomando por etapa |
| `feeds.py` | Recorre la cadena `rel="next"` de los feeds ATOM de PLACSP, con caché y parada por fecha |
| `codice.py` | Convierte cada entrada CODICE en un registro: expediente, órgano, importes, CPV, lotes, cierre, criterios, documentos y anuncios |
| `filtro.py` | Reglas de selección: fecha del anuncio, importe, tema y casos frontera |
| `pliegos.py` | Descarga de pliegos, texto por página, documentos aportados por revisión humana y validación de las fichas |
| `galicia.py` | Conector con el canal oficial de la plataforma gallega: sus RSS de suscripción |
| `informe.py` + `plantilla.html` | Excel, informe web y PDF |
| `data/` | Selección del día, triaje, fichas extraídas (`extract/`) y notas del informe |
| `tests/` | 31 tests, con fragmentos de los feeds oficiales como fixtures |
| `SPEC.md` | Especificación del proyecto: objetivo, alcance, stack, estructura, fuentes, reglas, pasos y riesgos |

## Tiempo

Lo que pedía el reto (la lista y los cuatro bloques) estuvo listo en unos 70 minutos de trabajo efectivo. El resto se dedicó a convertirlo en un sistema, con revisión independiente del código y una solución para Galicia. **Con el sistema montado, un día nuevo cuesta unos 12–15 minutos**, de los que una persona pone 5–10.

## Límites conocidos

- **Galicia (AMTEGA).** Su plataforma no ofrece un canal automatizado para los pliegos y su robots.txt no permite rastrear las fichas. Los datos salen de su RSS oficial y los pliegos van a la **cola de revisión humana** (en esta tirada, resuelta: 1 de 17). Hay preparada una petición a la AMTEGA para que abran un canal de reutilización.
- **Cierre.** Casi ningún pliego da la fecha, solo un plazo. La fecha y la hora salen del anuncio oficial.
- **Filtro.** Mira el CPV y el título, así que una licitación con un CPV ajeno y un título genérico podría escaparse. Se auditaron con Claude Code los 42 títulos dudosos del día.
- **Procedimiento 14.** No figura en la lista oficial de códigos (versión 2.07). Los cuatro pliegos que lo usan citan el art. 159.6 LCSP (abierto simplificado abreviado).

## Siguiente paso: que funcione solo cada día

- **Cada día.** El mismo pipeline en un cron a las 7:00 (VPS o GitHub Actions), leyendo solo lo nuevo del feed desde la última fecha procesada. La extracción, con la API de Claude y salida JSON validada. Por la mañana, un resumen por email o Slack con lo nuevo, lo que cierra en 3 días y las rectificaciones.
- **Plataformas autonómicas.** La mayoría ya llega agregada a PLACSP. Lo que falta, sobre todo pliegos y criterios, se completa con un conector por plataforma que use su canal oficial. Lo que ningún canal legítimo da va a la cola de revisión humana, que señala dónde merece la pena pedir acceso o construir el siguiente conector.
- **Como SaaS.** Un perfil por cliente (CPV, zona, importe, certificaciones como ENS o ISO) y, para cada licitación, el encaje explicado en dos frases, el calendario de plazos y las alertas de rectificaciones.

---

Alexandru Mihai · noviembre de 2026
