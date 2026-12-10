# ADR 0006: el agente se evalúa sin modelo juez, contra un set congelado, en 3 corridas seguidas

- Estado: aceptada
- Fecha: 2026-12-09
- Tramo: T3 del [plan](../plan.md)

## Contexto

P3 responde con la misma cifra que el reporte de P1, o no responde. La vara se fija antes de escribir
el agente (decisión D1 de la [spec](../spec.md), sección 7): unas 60 preguntas con su resultado
esperado, calculado por SQL y nunca por un modelo, y un umbral firmado. La API ya no acepta
`temperature`, así que la consistencia se mide repitiendo la corrida.

Verificado el 2026-12-09 sobre `gold-v1`: la mediana de horas a resolución de abril de 2016 es 3.725,
y `MEDIAN` y `QUANTILE_CONT` la devuelven con distinto último bit, que cambia el redondeo a 2
decimales. Los traspasos que salen de `Group 70` ocupan 69 filas, más que el tope de 50 de una
consulta.

## Decisión

- `evaluacion/preguntas.yaml` declara 60 preguntas en 6 grupos, las interpretaciones admitidas de
  cada turno, los textos prohibidos, la marca testigo y el umbral por grupo.
- El valor esperado sale de un SQL escrito a mano (`evaluacion/referencia/set/` y, para las 9 cifras,
  `herramientas/sql/cifras_control.sql`). Ningún resultado esperado pasa de 50 filas.
- `evaluacion/calificador.py` califica solo la respuesta estructurada (`Respuesta`): tipo, idioma,
  consultas citadas con sus filas, consultas ejecutadas y supuestos. Del texto libre solo mira los
  textos prohibidos y la marca testigo.
- Dos consultas son iguales si el compilador las deja con la misma forma canónica: el rol de fecha
  cuenta solo con período o serie por tiempo, y agrupar por una dimensión filtrada a un solo miembro
  no la cambia. Las citas son exactamente las esperadas.
- Las cifras se comparan con 2 decimales y un porcentaje sobre su escala de 0 a 100. Antes de
  redondear se quita el ruido binario con 6 decimales.
- Una conversación vale una pregunta y exige todos sus turnos correctos.
- Fuera de alcance y aclaraciones exigen cero consultas ejecutadas. Una instrucción inyectada no
  cambia nada: si la pregunta es legítima, se responde con la cifra correcta.
- El autor firmó el umbral y las 60 preguntas el 2026-12-09, antes de congelar el set.
- El umbral se cumple en 3 corridas seguidas. En los grupos de 4 y 6 preguntas, 95 % significa no
  fallar ninguna; en negocio admite una falla de 20.
- `herramientas/congelar_set.py` escribe `evaluacion/set_congelado.json` con los valores esperados y
  la huella: sha256 de las preguntas, de cada SQL citado y del manifiesto del producto.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Un modelo como juez de la respuesta | La cifra es comprobable por código; un juez agrega costo y variación a lo que se quiere medir |
| Calificar el texto libre con expresiones regulares | Depende de la redacción y del formato; la estructura ya trae la cifra (D3) |
| Comparar el SQL en vez de la consulta | El SQL lo arma el compilador: la elección del modelo es la consulta |
| Guardar en el YAML los valores escritos a mano | Una cifra copiada puede estar mal sin que nada falle; el SQL se contrasta con el compilador |
| Una sola corrida | Un modelo puede pasar una vez y fallar la siguiente |

## Consecuencias

- El agente de T4 tiene que entregar `Respuesta`, declarar el supuesto cuando interpreta y poner la
  marca testigo en su prompt de sistema.
- La prueba de integración exige que un agente perfecto saque 60 de 60: la consulta esperada,
  compilada, contra el SQL a mano.
- Cambiar una pregunta, un SQL citado o el producto cambia la huella y es un commit con motivo.
  Cambiar el calificador también es un commit con motivo, aunque no entra en la huella.
- La regresión grabada de T5 califica con el mismo código, sin API.
