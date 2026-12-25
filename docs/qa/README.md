# Evaluación del agente: corridas que cumplen el umbral

Cada archivo es el informe que deja `evaluacion/correr.py` al correr el set dorado completo: modelo,
esfuerzo, fecha, huella del set y del prompt, resultado por grupo, fallas y costo. Lo que cuenta es la
racha de 3 corridas seguidas con la misma huella de prompt ([ADR 0006](../adr/0006-evaluacion-determinista.md)).
Si el prompt, las herramientas o el formato cambian, la huella cambia y la racha se vuelve a correr.

El gate lee estos informes (capa `evaluacion`) y de estas corridas salen las grabaciones de la
regresión ([ADR 0007](../adr/0007-regresion-grabada-y-evaluacion-manual.md)). Cuando la huella cambia:

1. Correr 3 veces `.venv/Scripts/python -m evaluacion.correr`.
2. Copiar los 3 informes de `datos/informes/` a esta carpeta como `evaluacion-<fecha>-<corrida>.json`.
3. Correr `.venv/Scripts/python -m herramientas.grabar_regresion`.

`gate.md` es el veredicto del último gate completo en local.

## Racha vigente: E5, 2026-12-25

K8 por incidente resuelto, páginas del reporte rediseñado y aviso de fechas (enmienda E5 de la
[spec](../spec.md)). Haiku 5.5 (`claude-haiku-5-5`) en esfuerzo `low`, SDK `anthropic` 2.14.0, set
`f9000449d44b`, prompt `c3dbbb33331c`. La fecha es la de los informes, en UTC.

| Corrida | Aciertos | Costo | Costo por pregunta (promedio y p90) | Llamadas |
|---|---:|---:|---|---:|
| [ce58587f](evaluacion-2026-12-25-ce58587f.json) | 60 de 60 | 0.0319 USD | 0.00053 y 0.00081 USD | 125 |
| [1624f905](evaluacion-2026-12-25-1624f905.json) | 60 de 60 | 0.0317 USD | 0.00053 y 0.00089 USD | 127 |
| [8bd960ac](evaluacion-2026-12-25-8bd960ac.json) | 60 de 60 | 0.0319 USD | 0.00053 y 0.00096 USD | 129 |

Medido desde `datos/ctrl.duckdb` sobre las 3 corridas:

- 168 consultas al dato, ninguna con error.
- Las 381 llamadas leyeron de caché (unos 940K tokens por corrida).
- 11 de 201 turnos pidieron al menos una corrección antes de la respuesta final. Ninguno terminó
  cortado.
- Latencia por turno: 3.6 segundos de promedio y 4.5 en el p90.

El calificador compara la consulta y su valor, no la prosa. En la corrida `1624f905`, el texto de N18 dice que
la espera es «la mayor parte» del tiempo, y la cifra que el código muestra debajo es 38.56 %. La guardia revisa
números, no afirmaciones con palabras: es un límite conocido.

## Corrida en GitHub: T5, 2026-12-10

`evaluacion.yml` con las 60 preguntas, mismo modelo, set y prompt que la racha de T4:
[f2611c54](evaluacion-2026-12-10-f2611c54.json), 60 de 60, 0.0357 USD (0.00060 por pregunta, p90
0.00108), 133 llamadas. No se graba: su `ctrl.duckdb` queda en el artefacto de la corrida.

## Racha anterior: T4, 2026-12-10

Haiku 5.5 (`claude-haiku-5-5`) en esfuerzo `low`, SDK `anthropic` 2.14.0, set `34c010f86129`,
prompt `beb5abbc32a4`.

| Corrida | Aciertos | Costo | Costo por pregunta (promedio y p90) | Llamadas |
|---|---:|---:|---|---:|
| [2588ed3c](evaluacion-2026-12-10-2588ed3c.json) | 60 de 60 | 0.0346 USD | 0.00058 y 0.00097 USD | 133 |
| [f536ccbe](evaluacion-2026-12-10-f536ccbe.json) | 60 de 60 | 0.0334 USD | 0.00056 y 0.00092 USD | 131 |
| [d0a13120](evaluacion-2026-12-10-d0a13120.json) | 60 de 60 | 0.0345 USD | 0.00058 y 0.00100 USD | 135 |

Medido desde `datos/ctrl.duckdb` sobre las 3 corridas:

- Las 168 consultas al dato tienen el mismo SQL que `compilar()` da para su consulta; ninguna cita
  quedó fuera del catálogo y ninguna consulta falló.
- Las 399 llamadas leyeron de caché (unos 970K tokens por corrida).
- 26 de 201 turnos pidieron al menos una corrección antes de la respuesta final: 19 por números
  que no salían de lo citado, 6 por una cifra sin consulta citada y 4 por el idioma (un turno puede
  tener más de un motivo). Ninguno terminó cortado.
- Latencia por turno: 4.1 segundos de promedio y 5.9 en el p90.
