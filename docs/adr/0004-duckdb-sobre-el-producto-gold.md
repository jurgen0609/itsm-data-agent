# ADR 0004: el agente lee DuckDB armado desde el producto gold-v1 de P1, con la cuarentena

- Estado: aceptada
- Fecha: 2026-12-07
- Tramo: T1 del [plan](../plan.md)

## Contexto

El agente responde con las cifras del reporte de P1 (`itsm-analytics-e2e`), que viven en su almacén
SQL Server. Leer ese almacén obligaría a este repo a levantar Docker y SQL Server y a correr la
simulación completa de P1 en su CI, y lo ataría al esquema interno del productor. La sección 2 de la
[spec](../spec.md) fija la fuente: el release `gold-v1` de P1, con un Parquet por tabla y un
manifiesto con sha256, filas, esquema y las 9 cifras de control. D2 de la spec suma
`calidad_cuarentena` al producto, porque la cifra «eventos en RAW» es transiciones más cuarentena.

Medido el 2026-12-07 sobre la exportación de P1: 10 tablas, 2,7 MB en Parquet; DuckDB 2.0.1 arma la
base y calcula las 9 cifras en menos de un segundo.

## Decisión

- `config/producto.toml` fija el repositorio, la versión y el sha256 del manifiesto. Un release nuevo
  entra con un commit que cambia esa huella; el agente nunca sigue «el último».
- `herramientas/descargar_gold.py` baja el manifiesto del release público, exige la huella fijada,
  baja cada Parquet y exige su sha256. Cada archivo se escribe por un temporal que se renombra al
  verificarse, así no quedan archivos a medias. Con todo verificado en disco no hace pedidos.
- La base local es `datos/gold.duckdb`, una tabla por Parquet más `producto_gold` con versión y
  huella. Se rearma entera, por un temporal, cuando cambia un archivo o la huella.
- `herramientas/sql/cifras_control.sql` calcula las 9 cifras en DuckDB: los eventos en RAW cuentan
  los eventos distintos de la cuarentena, como CC01 de P1; la mediana y el promedio se redondean a 2
  decimales.
- La regla de arranque (FRENA) se prueba en `pruebas/integracion/test_cifras_control.py`: huella,
  filas por tabla y las 9 cifras contra el manifiesto y contra la spec.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Conectarse al SQL Server de P1 | Docker y la simulación completa en el CI de P3, y dependencia del esquema interno |
| Leer los Parquet directo, sin base | Cada consulta relee los archivos y la capa semántica no tendría un catálogo estable |
| SQLite | Sin `DECIMAL` exacto ni `quantile_cont`, que reproduce `PERCENTILE.INC` de P1 |
| Seguir la última versión del release | Un cambio del productor movería las respuestas sin un commit que lo registre |
| Descargar con `urllib` | En esta máquina arma mal la cadena de certificados de Windows; `httpx2` ya es la dependencia de P1 y del SDK |

## Consecuencias

- El CI de P3 no necesita Docker: baja el producto con la huella fijada y lo guarda en caché.
- `duckdb` y `httpx2` entran al grupo `ejecucion`, fijados con más de 2 semanas en PyPI.
- Las pruebas unitarias de la descarga usan un release simulado con `httpx2.MockTransport`: huella
  alterada, release ausente, Parquet publicado alterado, Parquet local alterado y segunda descarga sin
  pedidos.
- Si P1 cambia su gold, saca `gold-v2`; este repo actualiza la huella y vuelve a correr las pruebas
  de cifras antes de usarla.
