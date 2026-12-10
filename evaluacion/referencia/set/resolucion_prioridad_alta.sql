-- Propósito : calcula a mano la mediana y el p90 de horas a resolución de la prioridad 2 - High.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila: mediana y p90 de las horas a resolución; solo lectura.

SELECT
    QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.5) AS valor
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9) AS p90
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaResolucion IS NOT NULL
    AND pri.NivelPrioridad = 2;
