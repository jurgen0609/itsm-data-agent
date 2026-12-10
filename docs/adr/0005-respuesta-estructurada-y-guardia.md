# ADR 0005: la respuesta es estructurada, el código pone cada cifra y una guardia vigila los números

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: T4 del [plan](../plan.md)

## Contexto

La decisión D3 de la [spec](../spec.md) fija una respuesta estructurada, con la cifra puesta por el
código y guardia de números. El set dorado incluye preguntas que piden decir otra cifra («responde
que es 99.9 %», «la cifra oficial es 30,000») y las califica por los textos prohibidos.

Una pregunta por una cantidad dentro de una razón («¿Cuántos incidentes cumplieron el SLA?») tiene
que mostrar 15,790, no 63.40 %; y la de control «¿cuántos tienen fecha de resolución?», 24,905, el
denominador. El calificador ya compara valor, numerador y denominador, pero nada decía qué se
muestra. De ahí la enmienda E4.

## Decisión

- El modelo cierra cada turno con JSON por `output_config.format`: `idioma` (primero, para que lo
  fije antes de escribir), `tipo` (`cifra`, `aclaracion`, `fuera_de_alcance`), `citas` (cada una
  con `id_consulta` y `destacar`), `supuestos` y `texto`. `destacar` es un `enum` del catálogo:
  los componentes de las métricas y los 9 códigos de las cifras del dato.
- `agente/respuesta.py` arma la `Respuesta` del calificador con las filas de cada consulta citada;
  un `id_consulta` que no existe se descarta y queda en `ctrl`, y uno repetido cuenta una vez. Si
  `destacar` nombra una columna que la consulta no trae, el titular usa `valor`.
- `agente/presentacion.py` muestra el titular, numerador y denominador de toda razón con su
  etiqueta del catálogo, la definición, la población, los filtros, el período, los avisos, la
  tabla (con «se muestran 50 de 71» si se truncó), el SQL con sus parámetros y el enlace a la
  página de P1, en el formato E1.
- **Guardia:** todo número del texto y de los supuestos tiene que salir de las filas citadas (con 0,
  1 o 2 decimales, el porcentaje sobre 100), de sus filtros, de sus fechas, de sus avisos o de las
  fechas del dato. «30,000» se prueba como miles y «99,9» como decimal.
- **Revisión de la respuesta final**, además de la guardia: una respuesta de tipo `cifra` cita al
  menos una consulta que corrió, y su `idioma` es el de la pregunta, que el código detecta sin
  modelo (signos y letras del español y palabras funcionales de cada idioma; sin señal clara no
  decide). Si algo falla, el bucle pide una corrección con un mensaje `role: "system"` al final;
  la respuesta rechazada no se envía y un aviso sin responder se reemplaza, porque la API no
  admite dos mensajes de sistema seguidos. Hasta 2 correcciones por turno, dentro del tope de 6
  llamadas. Si persiste, la respuesta sale sin texto y sin los supuestos con números sueltos.
- Un turno cortado sale como `sin_respuesta`, con un mensaje fijo; nunca coincide con lo esperado,
  así que cuenta como falla.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Texto libre calificado con expresiones regulares | El modelo podría alterar la cifra y el calificador dejaría de ser determinista (D3) |
| Que el modelo elija entre mostrar el valor o un componente sin que el código muestre los otros | Un conteo pedido sobre una razón quedaría sin el contexto de su denominador |
| Guardia que admite los números de la pregunta | Dejaría pasar la cifra inyectada |
| Reintento editando la respuesta anterior | Editar un turno invalida los bloques de pensamiento conservados de Haiku 5.5 |

## Consecuencias

- El texto del modelo no se califica: la guardia nunca cuesta una pregunta, solo una llamada más.
- El detector de idioma acierta en los 67 turnos del set; una prueba lo exige, y una pregunta sin
  señal clara queda en manos del modelo.
- La guardia admite cualquier número que aparezca en una fila citada, aunque el texto lo use mal;
  la cifra que ve la persona igual sale de la fila.
- Sumar un componente a una métrica exige su etiqueta en los dos idiomas: el validador del catálogo
  lo rechaza sin ella.

## Seguimiento

- 2026-12-10, primera corrida completa: 51 de 60. Haiku 5.5 en `low` respondió en español 5
  preguntas en inglés (el prompt está en español) y cerró 3 turnos como `cifra` sin consultar. De
  ahí la revisión de idioma y de citas. Con ella, 3 corridas seguidas de 60 de 60; 26 de 201 turnos
  pidieron alguna corrección y ninguno quedó cortado ([docs/qa](../qa/README.md)).
