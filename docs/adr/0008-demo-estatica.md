# ADR 0008: la demo es estática, con una galería generada y un video, sin servidor público

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: T6 del [plan](../plan.md)

## Contexto

El repo pasa a público y quien lo visita tiene que ver al agente responder sin instalar nada. Cada pregunta en
vivo gasta la clave del portafolio, que tiene un tope de gasto mensual
([spec](../spec.md), sección 8), y una caja de texto abierta recibe cualquier cosa, incluidas instrucciones
escondidas. Las respuestas reales ya existen: la racha de T4 está grabada para la regresión
([ADR 0007](0007-regresion-grabada-y-evaluacion-manual.md)), y la última corrida completa está en `docs/qa/`.

## Decisión

- La demo pública es una [galería](../galeria.md) de 8 conversaciones de la corrida grabada más reciente, una por
  tipo de caso (cifra de control en español y en inglés, negocio, tabla, repregunta, ambigua, fuera de alcance e
  inyección), y un video corto de una sesión en vivo de la CLI.
- `herramientas/generar_vitrina.py` repite cada conversación sin API con la misma función de la CLI
  (`agente.cli.conversar`) y un cliente que devuelve las respuestas grabadas: cada bloque es lo que muestra la
  consola, con su SQL y su enlace.
- El mismo generador escribe los bloques de cifras del README desde la última corrida completa vigente, la que
  elige la capa `evaluacion`, y el diccionario de métricas desde el catálogo.
- La capa `documentacion` del gate corre el generador en modo `--revisar` y da NO-GO si el README, la galería o el
  diccionario difieren de lo que sale de lo versionado, o si el README tiene un monto en USD o un «N de 60
  preguntas» fuera de un bloque generado.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Demo en vivo con tope diario de gasto | Cuesta por visita, expone la clave a abuso y la inyección a cualquiera; queda en el camino de crecimiento |
| Galería desde el `ctrl.duckdb` de la corrida en GitHub | El artefacto vence y el CI no podría regenerarla |
| Galería escrita a mano | Se desfasa del código en el primer cambio y nadie lo nota |
| Las 60 conversaciones | Ilegible: la galería muestra un caso por tipo, y el resto está en los informes |
| Cifras del README extraídas del texto con expresiones regulares | Frágil y con falsos positivos; los bloques marcados dicen qué se genera |
| Solo el video | No se puede leer el SQL ni copiar una respuesta, y no se prueba |

## Consecuencias

- La galería muestra la corrida grabada más reciente y las cifras del README, la última corrida completa: cuando
  una corrida en GitHub es posterior a la racha grabada, la galería lo dice y enlaza los dos informes.
- Una corrida nueva, una regrabación o un cambio del catálogo obligan a correr
  `.venv/Scripts/python -m herramientas.generar_vitrina` antes del pase; si no, el gate frena.
- La capa `documentacion` necesita el producto gold para repetir la galería, igual que la regresión.
- El video sale de una sesión real: se guarda lo que imprimió la CLI y cuánto tardó cada turno, y se dibuja como
  una terminal, sin la ventana ni el escritorio de la máquina (`herramientas/grabar_demo.py`). No lo regenera el gate: se vuelve a grabar si la
  CLI cambia lo que muestra, y se revisa a mano en el checklist de publicación.
