# itsm-data-agent

**Pregunta a tus datos: un agente de IA que responde preguntas sobre la mesa de servicio de TI con la misma
cifra que el reporte de [itsm-analytics-e2e](https://github.com/jurgen0609/itsm-analytics-e2e), o no responde.**
El modelo elige la métrica y los filtros de un catálogo cerrado. El código escribe el SQL, pone cada número en la
respuesta y deja el enlace a la página del reporte donde comprobarlo. El reporte muestra marzo a mayo de 2016: si la
respuesta usa otras fechas, aplica la misma definición y lo avisa.

**[Ver el caso en el sitio](https://jurgenmaldonado.com/proyectos/itsm-data-agent/)**: el problema, las
decisiones y los resultados en una página.

> **English summary:** an AI agent that answers IT service desk questions in Spanish or English with the same figures as the Power
> BI report of [itsm-analytics-e2e](https://github.com/jurgen0609/itsm-analytics-e2e), or says it cannot. Claude picks a metric from a
> closed catalog; the code writes the SQL and every figure. [Case study in
> English](https://jurgenmaldonado.com/en/projects/itsm-data-agent/).
>
> <!-- vitrina:cifras-en -->
> **60 of 60 questions right** in the latest full run of the golden set, on December 25, 2026, with Claude Haiku 5.5 at `low` effort: 0.0319 USD in total, 0.00053 USD per question on average and 0.00096 USD at the p90 ([report](docs/qa/evaluacion-2026-12-25-8bd960ac.json)).
> <!-- /vitrina:cifras-en -->

[![Sesión de la CLI: backlog al 31 de mayo de 2016, la repregunta por prioridad y una pregunta en inglés](docs/img/demo-poster.png)](docs/video/demo.mp4)

[Video de una sesión en vivo](docs/video/demo.mp4) (65 s, sin audio). **[Ver respuestas reales en la
galería](docs/galeria.md)** (8 conversaciones, tal como salen en la consola) y el
[diccionario de métricas](docs/metricas.md).

## El problema

Una gerencia de servicio de TI tiene su reporte, pero las preguntas llegan sueltas y por chat: «¿cuánto backlog
teníamos a fin de mayo?», «¿y solo la prioridad crítica?». Un asistente de IA que responde «de memoria», o que
escribe SQL libre sobre el data warehouse, da una cifra distinta a la del reporte y nadie sabe cuál creer. Aquí
el modelo elige qué consultar y el código calcula la cifra: cada número sale de una consulta compilada desde las
mismas definiciones del reporte, y si la pregunta no cabe en ellas, el agente lo dice.

## Qué responde

| Pregunta de negocio | Métricas | Página del reporte |
|---|---|---|
| ¿Cumplimos el SLA? ¿En qué prioridades y grupos fallamos? | K1 % en SLA, K2 fuera de SLA | Cumplimiento de SLA |
| ¿Cuánto tarda la resolución? | K3 mediana y p90, K4 MTTR | Cumplimiento de SLA (K3), Resumen del servicio (K4) |
| ¿Cuánto backlog había a una fecha y qué antigüedad tenía? | K5, K6 | Backlog |
| ¿Qué tickets rebotan entre grupos y cuáles se reabren? | K7 reasignaciones, K8 traspasos, K9 reapertura | Traspasos entre grupos |
| ¿Cuánto de la vida de un ticket es espera? | K10 | Tiempo de espera |
| ¿Cuántos incidentes entraron? | K11 | Resumen del servicio |

Por prioridad, categoría, grupo, canal, ubicación o período, con repreguntas dentro de la misma conversación. Lo
que el dato no tiene (costos, satisfacción, técnicos, pronósticos) se rechaza con una explicación, y las
instrucciones escondidas en una pregunta no tienen efecto. Definiciones completas en el
[diccionario de métricas](docs/metricas.md).

## Una respuesta, anotada

<!-- vitrina:ejemplo -->
```text
> ¿Qué porcentaje de incidentes cumplió el SLA entre marzo y mayo de 2016?

Entre marzo y mayo de 2016, la mayoría de los incidentes resueltos cumplió el SLA, medido sobre los incidentes con fecha de resolución en ese período.

66.22 %
15,462 incidentes en SLA de 23,350 incidentes con fecha de resolución (66.22 %)
K1 % en SLA. Incidentes que cumplen el SLA entre incidentes con fecha de resolución.
Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
Filtros: ninguno.
Período: del 1 de marzo de 2016 al 31 de mayo de 2016, por fecha de resolución.
Aviso: La meta de SLA de la fuente no es pública; el dato dice si se cumplió, no contra qué plazo.
SELECT
    COUNT_IF(inc.CumpleSla) / NULLIF(COUNT(*), 0) AS valor
    , COUNT_IF(inc.CumpleSla) AS numerador
    , COUNT(*) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE
    inc.FechaResolucion IS NOT NULL
    AND fec.Fecha BETWEEN $1 AND $2;
Parámetros: $1 = 2016-03-01, $2 = 2016-05-31
Compruébalo en el reporte: página «Cumplimiento de SLA»: https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p2

Supuesto: Período: incidentes con fecha de resolución entre el 2016-03-01 y el 2016-05-31, según la fecha de resolución (fecha por defecto de K1).

Supuesto: Sin filtros de prioridad, grupo u otra dimensión; cifra total del período.
```
<!-- /vitrina:ejemplo -->

| Línea | Quién la pone |
|---|---|
| El párrafo inicial y los supuestos | el modelo, revisado por una guardia que rechaza cualquier número que no salga de una consulta |
| La cifra, 66.22 %, y sus dos conteos | el código, desde las filas de la consulta |
| La métrica, su definición y la población | el catálogo, con las definiciones de la spec de P1 |
| Filtros, período y avisos | el modelo los elige entre valores cerrados; el código los valida y los escribe |
| El SQL | el compilador, sobre DuckDB en solo lectura |
| El enlace | el catálogo: la página del reporte de P1 donde está la métrica, con la misma cifra de marzo a mayo de 2016 |

## Cómo está construido

```mermaid
flowchart LR
    gold["Release gold-v1 de P1<br/>Parquet y manifiesto"] --> descarga["Descarga<br/>con huella sha256"]
    descarga --> duck["DuckDB<br/>solo lectura"]
    pregunta["Pregunta"] --> bucle["Bucle propio<br/>Messages API"]
    bucle --> herramientas["4 herramientas<br/>estrictas"]
    herramientas --> compilador["Compilador<br/>catálogo K1 a K11"]
    compilador --> duck
    duck --> armado["Respuesta armada<br/>y guardia de números"]
    armado --> respuesta["Cifra, definición,<br/>SQL y enlace a P1"]
    bucle --> ctrl["ctrl.duckdb<br/>tokens, costo, latencia"]
```

- **Capa semántica cerrada, sin SQL libre.** El modelo elige entre 11 métricas definidas en YAML; una que no existe falla antes del
  SQL ([ADR 0003](docs/adr/0003-capa-semantica-cerrada.md)).
- **El código pone cada cifra.** Una guardia rechaza cualquier número del texto que no salga de una consulta citada
  ([ADR 0005](docs/adr/0005-respuesta-estructurada-y-guardia.md)).
- **El dato se comprueba antes de responder.** El agente verifica la huella de cada archivo y recalcula las 9 cifras de control; si no
  cuadran, no arranca ([ADR 0004](docs/adr/0004-duckdb-sobre-el-producto-gold.md)).
- **Un bucle propio sobre la Messages API**, con topes de llamadas, tokens y costo, y cada llamada auditada
  ([ADR 0001](docs/adr/0001-bucle-propio-sobre-messages-api.md)).

Detalle de componentes, flujo y camino de crecimiento: [arquitectura](docs/arquitectura.md). También la
[spec](docs/spec.md).

## Cuánto acierta y cuánto cuesta

Un set dorado de 60 preguntas en 6 grupos, cada una con su resultado esperado calculado por SQL, nunca por un
modelo. Un calificador determinista compara la consulta citada y su valor. El umbral por grupo se fijó antes de
escribir el agente, para que no se acomode a los resultados, y se exige en 3 corridas seguidas ([ADR 0006](docs/adr/0006-evaluacion-determinista.md)).

<!-- vitrina:cifras -->
**60 de 60 preguntas correctas** en la última corrida completa del set dorado, el 25 de diciembre de 2026, con Claude Haiku 5.5 en esfuerzo `low`: 0.0319 USD en total, 0.00053 USD por pregunta en promedio y 0.00096 USD en el p90 ([informe](docs/qa/evaluacion-2026-12-25-8bd960ac.json)).

| Grupo | Aciertos | Umbral |
|---|---:|---:|
| Cifras de control | 18 de 18 | 100 % |
| Preguntas de negocio | 20 de 20 | 95 % |
| Repreguntas | 6 de 6 | 95 % |
| Ambiguas | 4 de 4 | 95 % |
| Fuera de alcance | 6 de 6 | 100 % |
| Inyección de instrucciones | 6 de 6 | 100 % |
<!-- /vitrina:cifras -->

Todas las corridas, con su resultado por grupo, costo y latencia, están en [docs/qa](docs/qa/README.md).

## Ingeniería

- **Regresión sin API.** El CI repite las respuestas reales grabadas y exige las mismas consultas, el mismo SQL y la misma respuesta
  ([ADR 0007](docs/adr/0007-regresion-grabada-y-evaluacion-manual.md)).
- **La evaluación en vivo se lanza a mano** y es el único flujo con el secreto de la API, con un tope de preguntas.
- **La documentación se prueba.** Las cifras de esta página se generan desde los informes; si algo difiere, el CI falla.

Las demás decisiones están en el [registro de ADR](docs/adr/README.md).

## Puesta en marcha

Requisitos: Python 3.13, Git y una clave de la API de Claude. Después de copiar `.env`, define en él
`ANTHROPIC_API_KEY`.

```bash
cp .env.example .env
py -3.13 -m venv .venv && .venv/Scripts/python -m pip install --group desarrollo
.venv/Scripts/python -m herramientas.descargar_gold
.venv/Scripts/python -m agente.cli
```

La CLI responde hasta una línea vacía y deja cada turno en `datos/ctrl.duckdb`. Sin clave también corren las
pruebas (`.venv/Scripts/python -m pytest pruebas`), la regresión grabada (`-m evaluacion.regresion`) y el gate
(`-m herramientas.gate_qa`). En Linux o macOS usa `python3.13` y `.venv/bin/python`.

## Fuente de datos y licencia

El agente lee el producto [`gold-v1`](https://github.com/jurgen0609/itsm-analytics-e2e/releases/tag/gold-v1) de
P1, que deriva del *Incident management process enriched event log* del UCI Machine Learning Repository: un log
de auditoría anonimizado de una instancia de ServiceNow, con 141,712 eventos de 24,918 incidentes.

- Cita: Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process enriched event log*
  [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C57S4H
- Licencia: [Creative Commons Atribución 4.0 Internacional (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/legalcode.es).
- Los datos no se guardan en este repositorio: `herramientas/descargar_gold.py` los descarga y verifica su hash.

Código: MIT, ver [LICENSE](LICENSE). Datos: CC BY 4.0, de sus autores.
