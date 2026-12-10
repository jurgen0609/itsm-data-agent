-- Propósito : guarda el SQL que el compilador emite para k03_tiempo_resolucion.
-- Entradas  : el producto gold; parámetros: $1 = 2016-03-01, $2 = 2016-05-31.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    fec.AnioMes AS mes
    , MEDIAN(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9) AS p90
FROM hecho_incidente AS inc
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE
    inc.FechaResolucion IS NOT NULL
    AND fec.Fecha BETWEEN $1 AND $2
GROUP BY ALL
ORDER BY mes;
