# ADR 0007: el CI repite las respuestas grabadas y la evaluación en vivo se lanza a mano

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: T5 del [plan](../plan.md)

## Contexto

El umbral de la [spec](../spec.md) se mide con el modelo en vivo
([ADR 0006](0006-evaluacion-determinista.md)): cuesta, varía y necesita la clave. Aun así, cada
cambio del código tiene que demostrar que no rompe lo que el set ya probó. `ctrl` guarda la respuesta
completa de la API en cada llamada desde T4.

## Decisión

- `herramientas/grabar_regresion.py` versiona en `evaluacion/grabaciones/` las 3 corridas de la racha
  vigente, sin las firmas del pensamiento.
- `evaluacion/regresion.py` repite cada conversación con un cliente que devuelve esas respuestas. El
  bucle, las herramientas, la guardia y el calificador son los reales, sobre el gold real. Exige las
  mismas llamadas, consultas, SQL, filas y respuesta armada, y el umbral por grupo.
- Una grabación es de un modelo, un esfuerzo, un set y un prompt. Si uno cambia, está vencida y el
  gate frena con los comandos a correr.
- El gate (`herramientas/gate_qa.py`) tiene dos niveles: `rapido` en cada pull request y `completo`
  con la etiqueta `pase-a-prod`, en `main` y a mano. La capa `evaluacion` exige que las 3 últimas
  corridas completas versionadas en `docs/qa/` sean de lo actual y estén en el umbral.
- `evaluacion` y `documentacion` corren también en el CI: leen archivos versionados y no cuestan.
- `evaluacion.yml` es el único flujo con el secreto: se lanza a mano, con un límite de preguntas.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Llamar a la API en cada pull request | Cuesta, la respuesta varía entre corridas y expone el secreto a cada rama |
| Un doble escrito a mano por pregunta | Probaría lo que se cree que contesta el modelo, no lo que contestó |
| Comparar solo los informes | No ejercita el bucle, las herramientas ni la guardia |
| Grabar una sola corrida | Cubre menos caminos de corrección de la guardia |
| Un job de CI por capa, como en P1 | Aquí no hay base ni contenedores que separar: cada job pagaría la instalación |
| `evaluacion` solo en local | El pase a producción dependería de acordarse de correrla |

## Consecuencias

- La regresión no ve si el modelo contestaría distinto hoy: eso solo lo mide la evaluación en vivo.
- Cambiar el prompt, una herramienta o el modelo obliga a 3 corridas en vivo y a regrabar.
- Cambiar el código que arma la respuesta o las consultas también frena: si el cambio es querido, se
  regraba desde 3 corridas nuevas.
- Las grabaciones suman menos de 1 MB al repo y quedan fuera de la revisión de redacción.
