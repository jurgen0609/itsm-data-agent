# ADR 0003: el agente consulta una capa semántica cerrada, no escribe SQL, y las cifras del dato están en el catálogo

- Estado: aceptada
- Fecha: 2026-12-09
- Tramo: T2 del [plan](../plan.md)

## Contexto

P3 responde con la misma cifra que el reporte de P1, o no responde. Un modelo que escribe SQL puede
contar otra población sin que nada falle: «incidentes que cumplieron el SLA» da 15,803 sobre todos
los incidentes y 15,790 sobre los resueltos, que es K1. La [spec](../spec.md) (secciones 1, 4 y 5)
deja fuera el SQL libre y fija las 11 métricas de P1.

La sección 9 pide además que las 9 cifras de control salgan por el compilador, y 3 de ellas (eventos
en RAW, eventos en `hecho_transicion` e incidentes con `made_sla` verdadero) no salen de K1 a K11. De
ahí la enmienda E2.

Verificado el 2026-12-09: sqlfluff 4.5.0 con dialecto DuckDB no parsea `?` ni `$nombre`; `$1` sí, y
DuckDB 2.0.1 lo acepta.

## Decisión

- `semantica/metricas.yaml` declara por métrica el hecho y su grano, la población, los componentes
  (con numerador y denominador en las razones), las dimensiones y los roles de fecha permitidos, las
  advertencias y la página de P1. `semantica/dimensiones.yaml` declara las dimensiones.
  `semantica/catalogo.py` rechaza una referencia que no existe.
- `semantica/compilador.py` arma el SQL solo con fragmentos del catálogo. Los valores de la consulta
  viajan como parámetros posicionales (`$1`, `$2`). Una métrica, una dimensión, un miembro o una
  fecha que el catálogo no admite falla antes de generar SQL.
- Los miembros válidos se leen de las dimensiones del producto, incluidos los de «Sin dato».
- La sección `cifras_del_dato` lista las 9 cifras: 6 apuntan al componente de su métrica y 3 declaran
  su regla, grano y población. El compilador las devuelve en una sola consulta (E2).
- Reglas que aplica el compilador, no el modelo: una serie por mes sin período muestra marzo a mayo
  de 2016 y lo avisa (D4 de P1); sin período, la respuesta avisa la concentración de las aperturas;
  la antigüedad del backlog siempre agrupa por tramo; el backlog exige fecha de corte.
- Cada métrica tiene un SQL de referencia escrito a mano en `evaluacion/referencia/`. El SQL
  compilado de esas consultas y el de las cifras se guarda en `pruebas/sql_compilado/`.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| SQL libre generado por el modelo, con validación del árbol | La validación evita escrituras, no una población equivocada; queda en el camino de crecimiento, marcado como no certificado |
| Catálogo generado desde el TMDL de P1 | Traducir DAX a SQL es un proyecto aparte; con 11 métricas, una copia probada contra la referencia cuesta menos |
| Una capa semántica de terceros | Otra dependencia y otro formato para 11 métricas y 10 tablas |
| Medir las 3 cifras de regla propia con una dimensión `cumple_sla` en K11 | Dejaba 15,790 y 15,803 para preguntas casi iguales, y los eventos seguían sin métrica |
| Dejar esas 3 cifras solo en `cifras_control.sql` | La sección 9 pide que las 9 salgan por el compilador |

## Consecuencias

- Una pregunta fuera del catálogo no tiene respuesta: el agente lo dice y ofrece las métricas que
  tiene.
- Sumar una métrica es una entrada en el catálogo, su SQL de referencia y su archivo compilado.
- Las pruebas exigen: cada métrica igual a su referencia, las 9 cifras iguales al manifiesto y a
  `herramientas/sql/cifras_control.sql`, el SQL guardado igual al que emite el compilador, cada
  dimensión ejecutable y con sqlfluff en verde, y las cifras de marzo a mayo iguales a las del
  prototipo de P1.
- Si P1 cambia una definición, el catálogo se actualiza a mano; la prueba de contraste lo detecta
  recién al fijar el producto nuevo y sus cifras.
- El tope de 50 filas por consulta lo aplica la herramienta `consultar_metrica` (T4).
