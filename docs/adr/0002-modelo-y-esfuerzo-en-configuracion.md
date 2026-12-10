# ADR 0002: el modelo y el esfuerzo viven en la configuración y cambiarlos obliga a correr el set

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: T4 del [plan](../plan.md)

## Contexto

La decisión D5 de la [spec](../spec.md) fija Haiku 5.5 en esfuerzo `low`, con `medium` como primer
escalón si no llega al umbral y Sonnet 5.5 solo después, con un ADR que compare. El umbral firmado es
59 de 60 en 3 corridas seguidas ([ADR 0006](0006-evaluacion-determinista.md)). `temperature` ya no
se acepta, así que la consistencia se mide corriendo el set, no se fija.

Precio verificado el 2026-12-10 en la página de precios de Claude: Haiku 5.5 a 0.10 USD por millón
de tokens de entrada y 0.50 de salida con prompts de 100K o menos, 0.50 y 2.50 por encima; lectura de
caché a 0.1 veces la entrada y escritura de 5 minutos a 1.25 veces.

## Decisión

- `config/agente.toml` declara `modelo` (`claude-haiku-5-5`), `esfuerzo` (`low`) y los topes. El
  código no tiene ningún id de modelo ni esfuerzo escrito.
- `config/precios.toml` declara el precio por modelo con su fecha y su fuente; `agente/costo.py`
  calcula el costo de cada llamada desde su `usage`, con la tarifa corta o la larga según el prompt
  completo.
- Cada corrida guarda en `ctrl.corrida` el modelo, el esfuerzo, la versión del SDK y la huella del
  prompt. El informe de la evaluación los publica junto al resultado por grupo y el costo.
- Cambiar el modelo o el esfuerzo es un commit en `config/agente.toml` con su corrida del set: sin 3
  corridas en verde, el cambio no se integra.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Modelo y esfuerzo como constantes en el código | Un cambio de modelo quedaría mezclado con cambios de lógica y sin una corrida que lo respalde |
| Variables de entorno | No quedan versionadas: la corrida publicada no diría con qué se midió |
| Precio escrito en el código | Cambia sin aviso; con fecha y fuente en un archivo se ve cuándo se verificó |

## Consecuencias

- Subir a `medium` o cambiar de modelo es posible sin tocar código, pero no sin gastar 3 corridas.
- El precio se revisa a mano; si cambia, el costo publicado de corridas anteriores queda con el
  precio de su fecha.

## Seguimiento

- 2026-12-10: Haiku 5.5 en `low` cumple el umbral en 3 corridas seguidas, 60 de 60 cada una, con
  0.034 USD por corrida y 0.00057 USD por pregunta de promedio (0.00092 en el p90), medido desde
  `ctrl`. No hizo falta subir a `medium` ([docs/qa](../qa/README.md)).
