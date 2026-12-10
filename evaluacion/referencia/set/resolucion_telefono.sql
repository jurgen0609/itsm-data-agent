-- Propósito : calcula a mano la mediana y el p90 de horas a resolución del canal Phone.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila: mediana y p90 de las horas a resolución; solo lectura.

SELECT
    QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.5) AS valor
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9) AS p90
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE
    inc.FechaResolucion IS NOT NULL
    AND can.NombreCanal = 'Phone';
