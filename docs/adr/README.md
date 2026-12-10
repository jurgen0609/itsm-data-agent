# Registro de decisiones de arquitectura (ADR)

Cada decisión que cambia cómo se construye el proyecto queda en un ADR con contexto, decisión,
alternativas descartadas y consecuencias, según la [plantilla](plantilla.md). Se escribe en el tramo
del [plan](../plan.md) donde se toma; la sección 6 del plan lista los previstos. La decisión no se
reescribe: si cambia, se agrega un ADR nuevo que la reemplaza; lo que pasó después con sus
consecuencias se anota al final como seguimiento.

| ADR | Decisión | Tramo | Fecha | Estado |
|---|---|---|---|---|
| [0003](0003-capa-semantica-cerrada.md) | El agente consulta una capa semántica cerrada, no escribe SQL, y las cifras del dato están en el catálogo | T2 | 2026-12-09 | aceptada |
| [0004](0004-duckdb-sobre-el-producto-gold.md) | El agente lee DuckDB armado desde el producto gold-v1 de P1, con la cuarentena | T1 | 2026-12-07 | aceptada |
| [0006](0006-evaluacion-determinista.md) | El agente se evalúa sin modelo juez, contra un set congelado, en 3 corridas seguidas | T3 | 2026-12-09 | aceptada |
