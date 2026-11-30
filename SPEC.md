# Spec: radar de licitaciones TIC (24/11/2026)

> v1 · 29/11/2026 · Alexandru Mihai

## 1. Contexto y objetivo

Impulsax desarrolla webs, software e inteligencia artificial y quiere saber qué licitaciones públicas encajan con lo que hace. Revisar a mano las plataformas de contratación cada día no escala: en un solo día se publican cientos de licitaciones en España y casi todas son de otra cosa.

**Objetivo:** encontrar todas las licitaciones publicadas en España el **24/11/2026** relacionadas con desarrollo web, software e inteligencia artificial con un **importe inferior a 70.000 €**. De cada una se entregan el expediente, el órgano, el título y el enlace directo, más cuatro bloques sacados de los pliegos (PCAP y PPT):

- **Qué piden:** el objeto y los trabajos, en 3–4 líneas.
- **Cuánto pagan:** importe sin IVA y con IVA, duración, prórrogas y forma de pago.
- **Baremo:** criterio, puntos y cómo se calcula, con la fórmula del precio y la baja temeraria.
- **Cierre:** fecha y hora exactas, y dónde se presenta la oferta.

**Éxito:** la lista coincide con la real de ese día, cada dato se puede comprobar en el pliego (lleva su página) y el informe dice a cuáles merece la pena presentarse y por qué.

**Requisito obligatorio:** solo canales oficiales y respetando el robots.txt de cada plataforma.

## 2. Alcance

### Incluye
- **Lectura de los feeds de datos abiertos** de la Plataforma de Contratación del Sector Público (PLACSP): perfiles de contratante y plataformas autonómicas agregadas.
- **Selección del día** por fecha del anuncio, tema e importe, y un **triaje** posterior en núcleo, periférica o fuera.
- **Casos frontera y exclusiones con su motivo**, para poder contrastar la lista.
- **Descarga de los pliegos** desde los enlaces del propio feed y su texto página a página.
- **Extracción de los cuatro bloques** con la página de cada dato y un validador de esquema.
- **Galicia:** datos desde su RSS oficial y pliegos por una cola de revisión humana (§5.2).
- **Informe** en Excel, web de una página y PDF.
- **Tests** del parser, del recorrido de los feeds, de las reglas de selección, de los pliegos y del informe.

### No incluye (v1)
- Contratos menores y anuncios previos: no son licitaciones abiertas.
- TED: por debajo de 70.000 € no se alcanza el umbral europeo.
- Ejecución diaria automática (§11, siguiente fase).

### Anti-objetivos
- Rastrear una web cuyo robots.txt lo prohíbe, o saltárselo con un navegador automatizado.
- Deducir un dato que no está en el pliego. Si no consta, se escribe «No consta».
- Que una licitación del día desaparezca sin dejar rastro. Toda exclusión queda listada con su motivo.

## 3. Stack y decisiones

| Pieza | Elección |
|---|---|
| Lenguaje | Python 3.11 |
| HTTP | `requests`, a una petición por segundo y con un User-Agent identificable |
| Feeds ATOM / CODICE | `xml.etree.ElementTree` (librería estándar) |
| PDF a texto | `pdftotext -layout` (poppler o xpdf), con una marca por página |
| Word a texto | `zipfile` (librería estándar) |
| Lectura de pliegos y triaje | Claude Code, con subagentes en paralelo y salida JSON validada |
| Excel | `openpyxl` |
| Web | Un único HTML con `string.Template` y CSS propio, sin dependencias |
| PDF del informe | Microsoft Edge en modo headless (`--print-to-pdf`) |
| Tests | `pytest` |
| Publicación | Sitio estático en Vercel o GitHub Pages |

### Enfoques considerados

**Fuente de datos**
- **Feeds ATOM de datos abiertos de PLACSP (elegido).** Se publican para reutilizarlos. Por el art. 347 de la LCSP, toda licitación española llega a PLACSP, directa o agregada desde las plataformas autonómicas, así que con dos feeds se cubre España.
- Rastrear el buscador web de PLACSP: su robots.txt dice `Disallow: /` y además se rompe con cualquier cambio de diseño.
- Agregadores privados: de pago y sin garantía de cobertura.

**Lectura de pliegos**
- **Claude Code con subagentes en paralelo (elegido).** Todos siguen las mismas reglas: cada dato con su página, «No consta» antes que deducir y la fórmula copiada literal. Un validador revisa cada ficha y una muestra se contrasta con el pliego original.
- Expresiones regulares: cada órgano redacta a su manera y algunas fórmulas solo existen como imagen dentro del PDF.
- Lectura manual: no escala a una ejecución diaria.

**Informe**
- **Excel, web de una página y PDF (elegido).** El Excel sirve para ordenar y contrastar, la web para leer y el PDF para imprimir o adjuntar.

## 4. Estructura del proyecto

```
licitaciones_2026/
├─ pipeline.py              orquestador: un subcomando por paso (§8)
├─ feeds.py                 recorre la cadena rel="next" de los feeds, con caché y parada por fecha
├─ codice.py                entrada CODICE → expediente, órgano, importes, CPV, lotes, cierre, criterios, documentos, anuncios
├─ filtro.py                reglas de selección (§6)
├─ galicia.py               conector con el RSS oficial de la plataforma gallega
├─ pliegos.py               descarga de pliegos, texto por página, documentos de revisión humana, validación de fichas
├─ informe.py               Excel, web y PDF
├─ plantilla.html           plantilla de la web
├─ index.html               redirige a web/ al publicar el repositorio como sitio estático
├─ requirements.txt
├─ data/
│  ├─ codigos/              listas oficiales de códigos CODICE (procedimiento y tipo de contrato)
│  ├─ seleccion.json        selección del día, embudo, frontera y excluidas
│  ├─ candidatas.md         la misma selección, en formato legible
│  ├─ triaje.json           grupo y motivo de cada candidata
│  ├─ autonomicas.json      datos de Galicia desde su RSS oficial
│  ├─ revision_humana.json  cola de revisión humana
│  ├─ extract/              una ficha JSON por licitación (§7)
│  ├─ notas.json            nota inicial, prioridades y límites del informe
│  ├─ raw/                  caché de los feeds (no se sube)
│  └─ docs/                 pliegos descargados (no se suben)
├─ out/                     Excel y PDF del informe
├─ web/index.html           informe web
└─ tests/                   pytest, con fragmentos reales de los feeds como fixtures
```

## 5. Fuentes de datos

### 5.1 PLACSP (principal)
- Perfiles de contratante: `https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom`
- Plataformas autonómicas agregadas: `https://contrataciondelestado.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom`
- El feed se recorre hacia atrás siguiendo `rel="next"` hasta pasar el 23/11. Cada página se guarda comprimida en `data/raw`, así que una segunda ejecución no vuelve a pedir nada.
- De cada licitación se queda su última versión. Las bajas que publica el feed (`at:deleted-entry`) se aplican.
- Los pliegos se descargan solo desde los enlaces del propio feed.

### 5.2 Galicia (complemento)
- El feed estatal no enlaza los pliegos de la Plataforma de Contratos Públicos de Galicia, y su robots.txt no permite rastrear las fichas.
- Los datos salen de su **RSS oficial** (`https://www.contratosdegalicia.gal/rss/ultimas-publicacions.rss`), enlazado desde su página de suscripción, que el robots.txt sí permite.
- Los pliegos van a una **cola de revisión humana** con el enlace directo. Cuando una persona deja los PDF en `data/docs/<slug>/` (`PCAP_1.pdf`, `PPT_1.pdf`, `OTRO_1.pdf`), la siguiente pasada los recoge sola.

### 5.3 robots.txt

| Plataforma | Qué dice | Qué se hace |
|---|---|---|
| PLACSP | `Disallow: /` para el portal | Solo los feeds de datos abiertos y los documentos que enlazan |
| Cataluña | Una petición por segundo, visitas entre las 18:00 y las 07:00 | Se respeta |
| Galicia | Solo permite páginas concretas, entre ellas la de suscripción | Solo su RSS oficial |

## 6. Reglas de selección

- **Fecha:** cuenta el primer anuncio de licitación (DOC_CN) publicado en el perfil del contratante. Una rectificación posterior no convierte la licitación en nueva.
- **Importe:** presupuesto base de licitación sin IVA. Si falta, el valor estimado. Si solo hay importe con IVA, se divide entre 1,21. Un importe de 0 € cuenta como «sin importe».
- **Avisos de importe:** cuando con IVA o por valor estimado se pasa de 70.000 €, y cuando el «sin IVA» del feed coincide con el valor estimado × 1,21, que indica que lleva el IVA dentro.
- **Tema:** CPV 72 o 48, o palabras clave en el título en castellano, catalán y gallego. Después, triaje en núcleo (desarrollo, web o IA), periférica (licencias, SaaS o soporte) o fuera.
- **Frontera:** lotes de menos de 70.000 € dentro de contratos mayores, procedimientos que ese día solo publicaron pliegos y licitaciones retiradas del feed.
- **Excluidas con motivo:** las TIC del día de 70.000 € o más y los anuncios previos.

## 7. Ficha de cada licitación

Cada licitación tiene su ficha en `data/extract/<slug>.json`:

```json
{
  "expediente": "2026/123",
  "que_piden": "3-4 líneas: objeto y trabajos",
  "cuanto_pagan": {"sin_iva": 50000.0, "con_iva": 60500.0, "duracion": "12 meses",
                   "prorrogas": "1 año más (máx. 2)", "forma_pago": "Mensual, factura electrónica"},
  "baremo": [{"criterio": "Precio", "puntos": "60", "como_se_calcula": "P = 60 × (Oferta mínima / Oferta i)"}],
  "formula_precio": "P = 60 × (Omin / Oi)",
  "baja_temeraria": "Art. 85 RGLCAP: ...",
  "cierre": {"fecha_hora": "05/12/2026 14:00", "donde": "Electrónicamente en PLACSP"},
  "fuentes": {"que_piden": "PPT p.2", "cuanto_pagan": "PCAP p.3", "baremo": "PCAP p.12-13", "cierre": "Anuncio + PCAP p.5"},
  "solvencia": "Económica: ...; técnica: ...",
  "mi_lectura": {"encaje": "alto", "texto": "2-3 frases"},
  "alertas": []
}
```

- Cada bloque cita la página de la que sale.
- Si un dato no está en el pliego, se escribe «No consta».
- Lo que no cuadra (erratas en una fórmula, contradicciones entre apartados) va a `alertas`.
- Los anexos con datos clave («ANEXOS PCAP», «Cuadro de características») se leen aunque exista PCAP.

## 8. Pasos

| # | Paso | Qué hace | Resultado |
|---|---|---|---|
| 1 | `python pipeline.py descargar` | Recorre los dos feeds hasta el 23/11 | `data/raw/` |
| 2 | `python pipeline.py seleccionar` | Aplica las reglas del §6 | `data/seleccion.json`, `data/candidatas.md` |
| 3 | Triaje con Claude Code | Clasifica cada candidata en núcleo, periférica o fuera | `data/triaje.json` |
| 4 | `python pipeline.py autonomicas` | Completa las licitaciones gallegas con su RSS oficial | `data/autonomicas.json` |
| 5 | `python pipeline.py pliegos` | Descarga PCAP y PPT, y saca el texto por página | `data/docs/<slug>/`, `data/revision_humana.json` |
| 6 | Extracción con Claude Code | Lee los pliegos y rellena la ficha del §7 | `data/extract/<slug>.json` |
| 7 | `python pipeline.py validar` | Comprueba el esquema de cada ficha | 0 errores |
| 8 | `python pipeline.py informe` | Genera el informe | `out/*.xlsx`, `web/index.html`, `out/*.pdf` |

## 9. Informe

- **Excel:** hojas Licitaciones, Baremos, Frontera y Método.
- **Web:**
  - Nota inicial con las conclusiones.
  - Regla de plazos y lista ordenada por grupo y fecha de cierre.
  - Las prioridades para Impulsax.
  - La cola de revisión humana.
  - Una ficha por licitación con su lectura, los cuatro bloques y las alertas.
  - Lo que quedó fuera, con su motivo.
  - Método y límites.
- **PDF:** la misma web, preparada para imprimir.

## 10. Riesgos

| Riesgo | Mitigación |
|---|---|
| Un órgano publica los datos clave fuera del PCAP | Se descargan también los anexos con datos clave |
| La fórmula del precio solo existe como imagen en el PDF | Se lee sobre el PDF y se cita la página |
| El feed usa un código de procedimiento que no está en la lista oficial (14) | Se deduce por el artículo que citan los pliegos (159.6 LCSP) y se marca |
| El feed rotula como «sin IVA» un importe con IVA | Aviso automático; manda el importe del pliego |
| Una plataforma no ofrece un canal automatizado para los pliegos | Cola de revisión humana con el enlace directo |
| El filtro por CPV y título deja escapar una licitación | Palabras clave en tres lenguas y auditoría de los títulos dudosos del día |
| Cambia el formato del feed | Parser con tests sobre fragmentos reales |

## 11. Fases

| # | Fase | Resultado verificable |
|---|---|---|
| 1 | Parser CODICE y recorrido de los feeds | Tests en verde con fragmentos reales |
| 2 | Reglas de selección | Tests de fecha, importe, tema, frontera y exclusiones |
| 3 | Selección real del 24/11 y triaje | Embudo: 20.044 entradas → 575 del día → 43 TIC → 19 por debajo de 70.000 € |
| 4 | Pliegos: descarga y texto | Texto por página de cada PCAP y PPT |
| 5 | Extracción de las fichas | `validar`: 0 errores en 17 fichas |
| 6 | Informe Excel, web y PDF | Informe generado y publicado |
| 7 | Galicia: RSS oficial y cola de revisión | Ficha gallega completa |
| 8 | Ejecución diaria | Cron a las 7:00 que solo lee lo nuevo; extracción con la API de Claude y salida validada; resumen por email o Slack con lo nuevo, lo que cierra en 3 días y las rectificaciones |

## 12. Verificación final

- **31 tests de pytest en verde:**
  - Parser CODICE (campos, lotes, entradas borradas).
  - Recorrido y caché de los feeds.
  - Reglas de selección.
  - Pliegos y documentos de revisión humana.
  - RSS de Galicia.
  - Informe: hojas, escapado del HTML y avisos.
- `python pipeline.py validar` termina con 0 errores.
- Una muestra de fichas, contrastada con su pliego original.
- La lista se puede contrastar con la oficial del día: las excluidas aparecen con su motivo.
