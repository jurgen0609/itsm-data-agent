-- Propósito : guarda el SQL que el compilador emite para k06_antiguedad.
-- Entradas  : el producto gold; parámetros: $1 = 2016-05-31.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    CASE
        WHEN DATE_DIFF('day', CAST(inc.FechaApertura AS DATE), CAST($1 AS DATE)) <= 1 THEN '0 a 1 días'
        WHEN DATE_DIFF('day', CAST(inc.FechaApertura AS DATE), CAST($1 AS DATE)) <= 7 THEN '2 a 7 días'
        WHEN DATE_DIFF('day', CAST(inc.FechaApertura AS DATE), CAST($1 AS DATE)) <= 30 THEN '8 a 30 días'
        ELSE 'Más de 30 días'
    END AS tramo_antiguedad
    , COUNT(*) AS valor
FROM hecho_incidente AS inc
WHERE
    inc.FechaApertura < CAST($1 AS DATE) + 1
    AND COALESCE(inc.FechaResolucion, inc.FechaCierre, CAST($1 AS DATE) + 1) >= CAST($1 AS DATE) + 1
GROUP BY ALL
ORDER BY MIN(DATE_DIFF('day', CAST(inc.FechaApertura AS DATE), CAST($1 AS DATE)));
