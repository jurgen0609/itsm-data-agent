-- Propósito : guarda el SQL que el compilador emite para k05_backlog.
-- Entradas  : el producto gold; parámetros: $1 = 2016-05-31.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    pri.NombrePrioridad AS prioridad
    , COUNT(*) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaApertura < CAST($1 AS DATE) + 1
    AND COALESCE(inc.FechaResolucion, inc.FechaCierre, CAST($1 AS DATE) + 1) >= CAST($1 AS DATE) + 1
GROUP BY ALL
ORDER BY MIN(pri.NivelPrioridad);
