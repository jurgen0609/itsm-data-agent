# Diccionario de métricas

<!-- Generado por herramientas/generar_vitrina.py desde lo versionado: no se edita a mano. -->

El agente solo responde con estas métricas: el modelo elige el identificador, los filtros y la agrupación, y el compilador escribe el SQL sobre DuckDB ([ADR 0003](adr/0003-capa-semantica-cerrada.md)). Cada definición es la de la spec de P1. Fuente: `semantica/metricas.yaml` y `semantica/dimensiones.yaml`.

| Id | Métrica | Tipo | Unidad | Página de P1 |
|---|---|---|---|---|
| K1 | % en SLA | razón | porcentaje | Cumplimiento de SLA |
| K2 | Incidentes fuera de SLA | conteo | incidentes | Cumplimiento de SLA |
| K3 | Tiempo de resolución, mediana | mediana | horas | Cumplimiento de SLA |
| K4 | MTTR | promedio | horas | Resumen del servicio |
| K5 | Backlog a una fecha | foto a una fecha de corte | incidentes | Backlog |
| K6 | Antigüedad del backlog | foto a una fecha de corte | incidentes | Backlog |
| K7 | Reasignaciones promedio | razón | reasignaciones | Traspasos entre grupos |
| K8 | Traspasos entre grupos | conteo | traspasos | Traspasos entre grupos |
| K9 | Tasa de reapertura | razón | porcentaje | Traspasos entre grupos |
| K10 | % del tiempo en espera | razón | porcentaje | Tiempo de espera |
| K11 | Volumen de incidentes | conteo | incidentes | Resumen del servicio |

## K1 % en SLA

Incidentes que cumplen el SLA entre incidentes con fecha de resolución. *Incidents that meet the SLA over incidents with a resolution date.*

- Nombre en inglés: % within SLA.
- Tipo: razón; unidad: porcentaje; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `numerador` = `COUNT_IF(inc.CumpleSla)` (incidentes en SLA); `denominador` = `COUNT(*)` (incidentes con fecha de resolución).
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Aviso: La meta de SLA de la fuente no es pública; el dato dice si se cumplió, no contra qué plazo.
- Página de P1: [Cumplimiento de SLA](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p2).

## K2 Incidentes fuera de SLA

Incidentes con fecha de resolución que no cumplen el SLA. *Incidents with a resolution date that do not meet the SLA.*

- Nombre en inglés: Incidents outside SLA.
- Tipo: conteo; unidad: incidentes; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `valor` = `COUNT_IF(NOT inc.CumpleSla)`.
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Aviso: La meta de SLA de la fuente no es pública; el dato dice si se cumplió, no contra qué plazo.
- Página de P1: [Cumplimiento de SLA](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p2).

## K3 Tiempo de resolución, mediana

Horas calendario de la apertura a la fecha de resolución derivada; mediana y p90. *Calendar hours from opening to the derived resolution date; median and p90.*

- Nombre en inglés: Resolution time, median.
- Tipo: mediana; unidad: horas; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `valor` = `MEDIAN(CAST(inc.HorasAResolucion AS DOUBLE))`; `p90` = `QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9)` (horas a resolución en el percentil 90).
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Página de P1: [Cumplimiento de SLA](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p2).

## K4 MTTR

Promedio de las horas calendario de la apertura a la resolución. *Average calendar hours from opening to resolution.*

- Nombre en inglés: MTTR.
- Tipo: promedio; unidad: horas; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `valor` = `AVG(inc.HorasAResolucion)`.
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Aviso: El promedio es secundario a la mediana, porque pocos casos muy largos lo inflan.
- Página de P1: [Resumen del servicio](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p1).

## K5 Backlog a una fecha

Incidentes abiertos hasta la fecha de corte y sin resolver al cierre de ese día. *Incidents opened by the cutoff date and still unresolved at the end of that day.*

- Nombre en inglés: Backlog at a date.
- Tipo: foto a una fecha de corte; unidad: incidentes; grano: un incidente.
- Población: Incidentes abiertos y sin resolver al cierre de la fecha de corte.
- Componentes: `valor` = `COUNT(*)`.
- Fechas: pide una fecha de corte.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, tramo de antigüedad.
- Página de P1: [Backlog](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p3).

## K6 Antigüedad del backlog

Backlog a la fecha de corte por tramo de días desde la apertura. *Backlog at the cutoff date by band of days since opening.*

- Nombre en inglés: Backlog age.
- Tipo: foto a una fecha de corte; unidad: incidentes; grano: un incidente.
- Población: Incidentes abiertos y sin resolver al cierre de la fecha de corte.
- Componentes: `valor` = `COUNT(*)`.
- Fechas: pide una fecha de corte.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, tramo de antigüedad.
- Página de P1: [Backlog](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p3).

## K7 Reasignaciones promedio

Suma de reasignaciones entre incidentes. *Sum of reassignments over incidents.*

- Nombre en inglés: Average reassignments.
- Tipo: razón; unidad: reasignaciones; grano: un incidente.
- Población: Todos los incidentes.
- Componentes: `numerador` = `SUM(inc.CantidadReasignaciones)` (reasignaciones); `denominador` = `COUNT(*)` (incidentes).
- Fechas: apertura, resolución, cierre; por defecto, apertura.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Página de P1: [Traspasos entre grupos](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p4).

## K8 Traspasos entre grupos

Cambios de grupo de los incidentes resueltos, con origen y destino conocidos; los cambios con «Sin grupo» se cuentan aparte. *Group changes of resolved incidents, with known source and target; changes involving «Sin grupo» are counted apart.*

- Nombre en inglés: Handoffs between groups.
- Tipo: conteo; unidad: traspasos; grano: un evento del log.
- Población: Cambios del grupo asignado en los incidentes con fecha de resolución.
- Componentes: `valor` = `COUNT_IF(tra.EsTraspasoGrupo)`; `cambios_sin_grupo` = `COUNT_IF(NOT tra.EsTraspasoGrupo)` (cambios con «Sin grupo»).
- Fechas: resolución; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, ubicación, canal, grupo origen, grupo destino, estado, día, mes, trimestre, año.
- Página de P1: [Traspasos entre grupos](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p4).

## K9 Tasa de reapertura

Incidentes con alguna reapertura entre incidentes con fecha de resolución. *Incidents reopened at least once over incidents with a resolution date.*

- Nombre en inglés: Reopen rate.
- Tipo: razón; unidad: porcentaje; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `numerador` = `COUNT_IF(inc.CantidadReaperturas > 0)` (incidentes reabiertos); `denominador` = `COUNT(*)` (incidentes con fecha de resolución).
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Página de P1: [Traspasos entre grupos](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p4).

## K10 % del tiempo en espera

Horas en los 4 estados «Awaiting» entre horas de la apertura a la resolución. *Hours in the 4 «Awaiting» states over hours from opening to resolution.*

- Nombre en inglés: % of time waiting.
- Tipo: razón; unidad: porcentaje; grano: un incidente.
- Población: Incidentes con fecha de resolución; quedan fuera los que no la tienen.
- Componentes: `numerador` = `SUM(inc.HorasEnEspera)` (horas en espera); `denominador` = `SUM(inc.HorasAResolucion)` (horas a resolución).
- Fechas: resolución, apertura, cierre; por defecto, resolución.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Aviso: Es una aproximación, porque el log no trae todas las actualizaciones de cada incidente.
- Página de P1: [Tiempo de espera](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p5).

## K11 Volumen de incidentes

Incidentes abiertos. *Opened incidents.*

- Nombre en inglés: Incident volume.
- Tipo: conteo; unidad: incidentes; grano: un incidente.
- Población: Todos los incidentes.
- Componentes: `valor` = `COUNT(inc.NumeroIncidente)`.
- Fechas: apertura, resolución, cierre; por defecto, apertura.
- Dimensiones: prioridad, categoría, subcategoría, grupo final, ubicación, canal, día, mes, trimestre, año.
- Página de P1: [Resumen del servicio](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9&pageName=p1).

## Cifras del dato

Las 9 cifras de control de P1. `estado_del_dato` las devuelve compiladas y el agente las compara con el manifiesto de `gold-v1` antes de responder.

| Código | Cifra | Origen |
|---|---|---|
| `eventos_raw` | Eventos en RAW | regla propia: Transiciones más eventos en cuarentena. |
| `eventos_transicion` | Eventos en hecho_transicion | regla propia: Todos los eventos publicados. |
| `incidentes` | Incidentes | K11 Volumen de incidentes, componente `valor` |
| `incidentes_resueltos` | Incidentes con fecha de resolución | K1 % en SLA, componente `denominador` |
| `incidentes_en_sla` | Incidentes con made_sla verdadero en el dato | regla propia: Todos los incidentes, con o sin fecha de resolución. |
| `mediana_horas_resolucion` | Mediana de horas a resolución | K3 Tiempo de resolución, mediana, componente `valor` |
| `promedio_horas_resolucion` | Promedio de horas a resolución | K4 MTTR, componente `valor` |
| `incidentes_reabiertos` | Incidentes reabiertos | K9 Tasa de reapertura, componente `numerador` |
| `suma_reasignaciones` | Suma de reasignaciones | K7 Reasignaciones promedio, componente `numerador` |

## Dimensiones

| Dimensión | En inglés |
|---|---|
| prioridad | priority |
| categoría | category |
| subcategoría | subcategory |
| grupo final | final group |
| grupo origen | source group |
| grupo destino | target group |
| ubicación | location |
| canal | channel |
| estado | state |
| día | day |
| mes | month |
| trimestre | quarter |
| año | year |
| tramo de antigüedad | age band |
