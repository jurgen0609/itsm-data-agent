# ADR 0001: el agente es un bucle propio sobre la Messages API, con 4 herramientas estrictas

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: T4 del [plan](../plan.md)

## Contexto

El agente tiene que elegir métrica, agrupación, filtros y período entre valores cerrados del
catálogo ([ADR 0003](0003-capa-semantica-cerrada.md)), dejar cada llamada y cada consulta en `ctrl`
y respetar topes por pregunta. La [spec](../spec.md) (secciones 5, 6 y 8) fija 4 herramientas con
`strict`, un tope de 50 filas y el registro de tokens, caché, costo y latencia por llamada.

Verificado el 2026-12-10: SDK `anthropic` 2.14.0 (publicado el 2026-11-24), que envía la versión de
API `2026-10-21` sobre `httpx2`; Haiku 5.5 acepta mensajes `role: "system"` a mitad de conversación
sin beta y conserva los bloques de pensamiento entre turnos, así que editar un turno anterior los
invalida.

Con 79 grupos, «el grupo con peor % en SLA» quedaba fuera de las 50 filas ordenadas de mayor a
menor; de ahí la enmienda E4.

## Decisión

- `agente/bucle.py` llama a `messages.create` sin streaming, con `thinking` adaptativo, esfuerzo y
  formato de salida en `output_config`, `tool_choice` automático y sin `temperature` ni prefill.
- Un punto de caché al final del sistema (herramientas y sistema, iguales en toda la corrida) y el
  `cache_control` de nivel superior para la cola de cada conversación. Las herramientas van
  ordenadas por nombre y el prompt no lleva fechas de reloj.
- El historial solo se agrega: `response.content` vuelve completo, bloques de pensamiento incluidos,
  y todos los `tool_result` de un mensaje van juntos. Las correcciones de la respuesta final van
  como mensaje `role: "system"` ([ADR 0005](0005-respuesta-estructurada-y-guardia.md)). Un turno
  cortado (`refusal`, `max_tokens`, tope o salida inválida) devuelve la conversación al punto
  anterior al turno: el prefijo sigue igual y no queda un `tool_use` sin resultado.
- Topes por turno: 6 llamadas y 0.02 USD; por corrida, 2 USD (`config/agente.toml`). Un error de
  conexión, de límite o del servidor corta el turno; un 400 se propaga, porque es un error del
  código.
- Herramientas (`agente/herramientas.py`): `listar_metricas`, `buscar_valor_dimension`,
  `consultar_metrica` y `estado_del_dato`, con `strict` y `additionalProperties: false`, todos los
  campos en `required` y lo opcional como nulo. Métricas, dimensiones, roles de fecha y orden van
  como `enum`; los miembros no (más de 500), los valida el compilador con sugerencias.
- `consultar_metrica` recibe `orden` (`natural`, `mayor_a_menor`, `menor_a_mayor`), corre la
  consulta completa, entrega 50 filas como máximo y declara `filas_totales` y `truncado` (E4).
- Antes de responder, `agente/arranque.py` compara la huella del manifiesto y las 9 cifras
  compiladas con el manifiesto; si no cuadran, el agente no arranca y dice por qué.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Tool runner del SDK | Está en beta y no expone el punto donde corre la guardia de números ni la vuelta atrás de un turno cortado |
| Managed Agents | El agente lee un DuckDB local de solo lectura; un sandbox remoto suma red y costo sin ganar nada |
| LangChain u otro marco | Otra capa entre el código y la API para 4 herramientas; esconde la petición que hay que auditar |
| Subir el tope de filas | No alcanza para 255 subcategorías ni 225 ubicaciones, y encarece cada turno |
| Devolver las 25 primeras y las 25 últimas | Mezcla dos preguntas en una respuesta |

## Consecuencias

- La petición completa se prueba sin red con un doble del cliente
  (`pruebas/integracion/test_bucle_doble.py`): caché, pensamiento, esfuerzo, herramientas estrictas
  y ausencia de `temperature`.
- Cambiar una herramienta, el sistema o el formato cambia la huella del prompt que guarda `ctrl` y
  obliga a volver a correr el set.
- Con `menor_a_mayor`, un grupo con 1 incidente fuera de SLA sale primero con 0 %; la respuesta lo
  deja visible con su numerador y denominador. Un piso de volumen sería una métrica nueva.
