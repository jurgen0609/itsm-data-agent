-- Propósito : guarda el SQL que el compilador emite para k01_pct_en_sla.
-- Entradas  : el producto gold; parámetros: $1 = 2016-03-01, $2 = 2016-05-31.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    pri.NombrePrioridad AS prioridad
    , COUNT_IF(inc.CumpleSla) / NULLIF(COUNT(*), 0) AS valor
    , COUNT_IF(inc.CumpleSla) AS numerador
    , COUNT(*) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE
    inc.FechaResolucion IS NOT NULL
    AND fec.Fecha BETWEEN $1 AND $2
GROUP BY ALL
ORDER BY MIN(pri.NivelPrioridad);
