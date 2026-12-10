# Registro de decisiones de arquitectura (ADR)

Cada decisión que cambia cómo se construye el proyecto queda en un ADR con contexto, decisión,
alternativas descartadas y consecuencias, según la [plantilla](plantilla.md). Se escribe en el tramo
del [plan](../plan.md) donde se toma; la sección 6 del plan lista los previstos. La decisión no se
reescribe: si cambia, se agrega un ADR nuevo que la reemplaza; lo que pasó después con sus
consecuencias se anota al final como seguimiento.

| ADR | Decisión | Tramo | Fecha | Estado |
|---|---|---|---|---|
| [0001](0001-bucle-propio-sobre-messages-api.md) | El agente es un bucle propio sobre la Messages API, con 4 herramientas estrictas | T4 | 2026-12-10 | aceptada |
| [0002](0002-modelo-y-esfuerzo-en-configuracion.md) | El modelo y el esfuerzo viven en la configuración y cambiarlos obliga a correr el set | T4 | 2026-12-10 | aceptada |
| [0003](0003-capa-semantica-cerrada.md) | El agente consulta una capa semántica cerrada, no escribe SQL, y las cifras del dato están en el catálogo | T2 | 2026-12-09 | aceptada |
| [0004](0004-duckdb-sobre-el-producto-gold.md) | El agente lee DuckDB armado desde el producto gold-v1 de P1, con la cuarentena | T1 | 2026-12-07 | aceptada |
| [0005](0005-respuesta-estructurada-y-guardia.md) | La respuesta es estructurada, el código pone cada cifra y una guardia vigila los números | T4 | 2026-12-10 | aceptada |
| [0006](0006-evaluacion-determinista.md) | El agente se evalúa sin modelo juez, contra un set congelado, en 3 corridas seguidas | T3 | 2026-12-09 | aceptada |
| [0007](0007-regresion-grabada-y-evaluacion-manual.md) | El CI repite las respuestas grabadas y la evaluación en vivo se lanza a mano | T5 | 2026-12-10 | aceptada |
| [0008](0008-demo-estatica.md) | La demo es estática: galería generada y video, sin servidor público | T6 | 2026-12-10 | aceptada |
