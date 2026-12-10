# Plan P3: Pregunta a tus datos

Estado: **aprobado** (2026-12-07), junto con la [spec](spec.md). Construye lo que define la spec en 7
tramos; cada tramo cierra con su prueba y no se pasa al siguiente sin cumplirla. El agente recién se
escribe en T4, con el umbral ya firmado. Se detiene a pedir el OK del autor en cuatro puntos, y
depende de afuera en tres.

## Ruta

| Tramo | Qué se hace | Depende de afuera | OK del autor | Hecho cuando |
|---|---|---|---|---|
| T0 Base del repo | Carpeta, git local, lint, licencia, spec y plan en `docs/` | | | `verificar.py` en verde |
| T1 Producto `gold-v1` | P1 exporta y publica; P3 descarga con huella | El DW de P1 cargado completo y D6 | Merge en P1 y release | Las 9 cifras exactas en DuckDB |
| T2 Capa semántica | Catálogo K1 a K11 y compilador a SQL de DuckDB | | | Cada métrica igual a su SQL de referencia |
| T3 Set dorado | Unas 60 preguntas, calificador y huella | | Firma del umbral | Set congelado con huella |
| T4 Agente | Bucle, herramientas, guardia, caché y `ctrl` | La clave de API con tope | | Umbral cumplido en 3 corridas |
| T5 Ingeniería | CI con regresión grabada, evaluación manual y gate | | Remoto privado y secreto | Gate GO |
| T6 Vitrina | README, ADR, galería, video y checklist | | Paso a público | Cero coincidencias en el escaneo |

T3 es la cifra de control del agente: el set antes que el código.

## 1. Estructura: un módulo por responsabilidad y el dato fuera del repo

```text
p03-itsm-data-agent/
  semantica/      metricas.yaml, dimensiones.yaml, catalogo.py, compilador.py
  agente/         bucle.py, herramientas.py, prompt.py, respuesta.py (estructura y guardia),
                  costo.py, ctrl.py, cli.py
  evaluacion/     preguntas.yaml, referencia/*.sql, calificador.py, correr.py, grabaciones/
  herramientas/   descargar_gold.py, generar_sql_compilado.py, gate_qa.py, generar_vitrina.py
  config/         agente.toml (modelo, esfuerzo, topes), precios.toml (con fecha y fuente)
  pruebas/        unitarias/, integracion/ (sobre el DuckDB real), sql_compilado/
  docs/           spec.md, plan.md, arquitectura.md, metricas.md, galeria.md, adr/, qa/
  datos/          ignorado: gold-v1/*.parquet, gold.duckdb, ctrl.duckdb
  raíz            .github/workflows/ci.yml y evaluacion.yml, .env.example, .gitattributes,
                  pyproject.toml, ruff.toml, .sqlfluff, LICENSE, README.md
```

En T6, `generar_galeria.py` pasó a ser `generar_vitrina.py`: además de la galería escribe las cifras del README
y el diccionario de métricas, y el gate lo corre para revisarlos ([ADR 0008](adr/0008-demo-estatica.md)).

El CI de P3 no necesita Docker ni SQL Server: baja `gold-v1` con la huella fijada y lo guarda en
caché. Es la razón de la decisión de motor del pitch.

## 2. Convenciones: las de P1, más las propias de un proyecto con API de pago

**Heredadas de P1**

- Python 3.13; dependencias en grupos PEP 735 (`ejecucion`, `desarrollo`), fijadas con 2 semanas o
  más publicadas en PyPI.
- `.gitattributes` con LF, comprobado con `git ls-files --eol`.
- Código, comentarios e identificadores en español según `code-toolkit:estilo-codigo`; nombre del
  repo en inglés.
- Commits con el correo `noreply` de GitHub; acciones del CI fijadas por SHA.
- Cada tramo con código cierra con los linters en verde y un commit.

**Propias de P3**

- `ANTHROPIC_API_KEY` solo en `.env`; se versiona `.env.example` enmascarado.
- Modelo, esfuerzo y topes en `config/agente.toml`: cambiarlos es un ADR y obliga a correr el set otra
  vez.
- El SDK oficial `anthropic`, que ya usa `httpx2` como P1; sin LangChain ni otro arnés.
- `.sqlfluff` con dialecto DuckDB, para el SQL de referencia y el compilado.
- Ninguna prueba del CI llama a la API.

## 3. Tramos: qué se entrega, cómo se verifica y cuándo está hecho

| Tramo | Entrega | Verificación | Hecho cuando |
|---|---|---|---|
| T0 Base | Carpeta `p03-itsm-data-agent/` con git local; `pyproject.toml`, `ruff.toml`, `.sqlfluff`, `.env.example`, `.gitattributes`, MIT y plantilla de ADR; spec y plan aprobados en `docs/`; la carpeta se suma al `.gitignore` del privado | ruff y sqlfluff leen la configuración; `git ls-files --eol` en `i/lf`; el privado no ve la carpeta | `verificar.py` en verde sobre lo creado |
| T1 Producto | En P1: exportador, manifiesto, prueba, `LICENSE` (D6), ADR y release `gold-v1` (detalle en la sección 4). En P3: `descargar_gold.py` y `test_cifras_control.py` | Las 9 cifras en DuckDB; una segunda descarga no baja nada; una huella alterada falla | Las 9 cifras salen exactas, la descarga es idempotente y la atribución CC BY 4.0 está en el README |
| T2 Semántica | `metricas.yaml` con la sección `cifras_del_dato` (E2 de la spec), `dimensiones.yaml`, validador del catálogo y compilador; un SQL de referencia por métrica; el SQL compilado de cada métrica y de las cifras del dato guardado en `pruebas/sql_compilado/` | Cada métrica contra su referencia; las 9 cifras compiladas desde `cifras_del_dato` cuadran con el manifiesto y con `herramientas/sql/cifras_control.sql`; un miembro o una métrica que no existe falla antes del SQL; sqlfluff sobre el compilado; el enlace con `pageName` abre su página de P1 | Todas las métricas tienen prueba y las 9 cifras también salen por el compilador, desde `cifras_del_dato` |
| T3 Set dorado | `preguntas.yaml` con los 6 grupos de la spec, el resultado esperado de cada pregunta y el calificador | El valor esperado sale del SQL de referencia; el calificador pasa sus propias pruebas con respuestas de ejemplo correctas e incorrectas | El autor firma el umbral en la spec y el set queda congelado con su huella |
| T4 Agente | Bucle propio con `strict` y `output_config.format`; las 4 herramientas; guardia de números; caché del prompt; topes; `ctrl`; CLI con repreguntas | Pruebas con doble de la API; el set completo 3 veces con Haiku 5.5 en `low`; costo por pregunta medido desde `ctrl` | Umbral en las 3 corridas, ninguna consulta fuera del catálogo y `cache_read_input_tokens` mayor que 0 |
| T5 Ingeniería | `ci.yml` (estilo, unitarias, cifras, semántica, regresión grabada, secretos); `evaluacion.yml` manual con tope de preguntas; `gate_qa.py` por capas y por nivel (`rapido` en cada PR, `completo` con la etiqueta `pase-a-prod`, como en P1); remoto privado `itsm-data-agent` | CI en verde; gate local con veredicto en `docs/qa/gate.md`; una grabación vencida falla con el aviso de qué correr | El gate da GO y la corrida en vivo queda registrada con modelo, fecha y costo |
| T6 Vitrina | README como caso de negocio (español con «English summary»), diagrama, los 8 ADR, diccionario de métricas, galería de la última corrida y un video corto | Checklist de publicación segura: lista de términos vetados, gitleaks, capturas y video revisados | Repo público con el CI en verde y la prueba de los 30 segundos pasada |

## 4. T1 toca un repo público: P1 publica su gold como producto, con PR y release

**En `itsm-analytics-e2e`**

1. Rama nueva desde `main`.
2. DW local con la carga completa, como el job `integracion` del CI: CC01 en 0.
3. `herramientas/exportar_gold.py`: lee el gold y la cuarentena con pyodbc y escribe Parquet con
   pyarrow, con esquema explícito (decimales y fechas sin perder precisión) y filas ordenadas por
   clave. Grupo nuevo `producto` en `pyproject.toml`.
4. `manifiesto.json`: versión, commit, fecha, y por tabla archivo, sha256, filas y esquema; las 9
   cifras de `cfg.cifra_control`.
5. Prueba marcada `dw`: el manifiesto cuadra con el DW.
6. D6: el párrafo del dataset pasa de `LICENSE` al README.
7. ADR 0016 de P1: el gold como producto de datos versionado.
8. PR con el CI en verde; merge squash con el OK del autor.
9. `gh release create gold-v1` con los Parquet y el manifiesto, con el OK del autor.

**En `p03-itsm-data-agent`**

1. `config/producto.toml` fija la versión y el sha256 del manifiesto.
2. `descargar_gold.py` baja el manifiesto, lo compara con la huella fijada, baja cada Parquet y
   verifica su sha256; si todo ya está y coincide, no baja nada.
3. Arma `datos/gold.duckdb` con las tablas del producto.
4. `test_cifras_control.py` calcula las 9 cifras y las compara con el manifiesto y con la spec.
5. Pruebas de huella alterada y de release ausente, con mensaje claro.

Si P1 cambia su gold, saca `gold-v2` y P3 actualiza la huella con un commit: el consumidor nunca lee
el esquema interno del productor.

## 5. Gate QA por capas: el veredicto GO exige también una evaluación en vivo vigente

| Capa | Qué corre | Dónde | Nivel |
|---|---|---|---|
| estilo | ruff; sqlfluff sobre el SQL de referencia y el compilado; `verificar.py` | CI y local (`verificar.py` solo local, como en P1) | rapido |
| unitarias | Catálogo, compilador, herramientas, guardia, costo y topes, con doble de la API | CI y local | rapido |
| cifra_control | Huella del producto y las 9 cifras en DuckDB | CI y local | rapido |
| semantica | Cada métrica contra su SQL de referencia | CI y local | rapido |
| regresion | El set completo con respuestas grabadas: mismas consultas y mismos valores, sin API | CI y local | completo |
| seguridad | gitleaks sobre la historia | CI y local | completo |
| evaluacion | Las 3 últimas corridas completas con el modelo, el set y el prompt actuales cumplen el umbral; si algo cambió, NO-GO hasta correrlas otra vez ([ADR 0007](adr/0007-regresion-grabada-y-evaluacion-manual.md)) | CI y local, con los informes versionados en `docs/qa/` | completo |
| documentacion | Enlaces relativos, ADR e índice, sin punto medio ni raya larga; desde T6, las cifras del README iguales a las de la última corrida | CI y local | completo |

La evaluación en vivo corre en `evaluacion.yml`, que solo se lanza a mano (`workflow_dispatch`, que en
un repo público solo puede disparar quien tiene escritura) y usa el secreto con un tope de preguntas.

## 6. ADR previstos: uno por decisión del pitch y de la spec

| ADR | Decisión | Tramo |
|---|---|---|
| 0001 | Bucle propio sobre la Messages API; descartados Managed Agents y LangChain | T4 |
| 0002 | Modelo y esfuerzo en la configuración; cambiarlos obliga a correr el set (D5) | T4 |
| 0003 | Capa semántica cerrada en vez de SQL libre, con las cifras del dato en el catálogo (E2) | T2 |
| 0004 | DuckDB sobre el producto `gold-v1` de P1, con la cuarentena (D2) | T1 |
| 0005 | Respuesta estructurada, cifra puesta por el código y guardia de números (D3) | T4 |
| 0006 | Evaluación determinista en 3 corridas con umbral firmado (D1) | T3 |
| 0007 | Regresión con respuestas grabadas en el CI y evaluación en vivo manual | T5 |
| 0008 | Demo estática: galería y video, sin servidor público | T6 |

## 7. Prerrequisitos

| Qué | Antes de | Nota |
|---|---|---|
| Docker Desktop abierto y el DW de P1 cargado completo en local | T1 | La imagen de SQL Server es CU27 GDR2; si el volumen anterior no abre, `docker compose down -v` y desplegar otra vez |
| D6 decidida | T1 | Cerrada el 2026-12-07; va en el mismo PR de `gold-v1` |
| Clave de API del portafolio con tope de 20 USD al mes | T4 | No frena T0 a T3 |
| Secreto `ANTHROPIC_API_KEY` en el repo privado | T5 | Lo carga el autor; la clave no pasa por el chat |

## 8. Riesgos y qué se hace con cada uno

| Riesgo | Señal | Qué se hace |
|---|---|---|
| DuckDB calcula distinto que el DAX de P1 | Una métrica no cuadra con su referencia o con el reporte | Funciones equivalentes elegidas a propósito (`quantile_cont` por `PERCENTILE.INC`); la diferencia se explica o la métrica no se publica |
| La respuesta cambia entre corridas | El set pasa una vez y falla la siguiente | 3 corridas seguidas; se arregla herramienta, catálogo o prompt, nunca el umbral |
| El modelo cambia o se retira | Aviso de deprecación | ID fijo en la configuración; cambiarlo es un ADR y el set corre otra vez |
| El gasto se dispara | Consumo de la clave | Topes por pregunta y por corrida, techo de la clave y un CI que no llama a la API |
| Inyección de instrucciones | Casos del set | Herramientas cerradas, solo lectura, guardia de números y marca testigo |
| Grabaciones vencidas frenan el CI | Falla la capa `regresion` | Es lo buscado: el aviso dice que corresponde una evaluación en vivo |
| El producto queda desactualizado | El manifiesto | Versión fijada; un release nuevo entra con un commit que cambia la huella |
| `pageName` no abre la página en Publish to web | La prueba de T2 | El enlace va al reporte y la respuesta nombra la página |

## 9. Después de T6

El caso de P3 se suma al sitio del autor como tramo propio, con su página, su tarjeta y su línea en el
CV y en el README de perfil, una vez que el repo es público.
