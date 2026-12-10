-- Propósito : calcula a mano K3, mediana y p90 por mes de resolución, de marzo a mayo de 2016 (D4).
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila por mes: mediana y p90 de las horas a resolución; solo lectura.

SELECT
    STRFTIME(inc.FechaResolucion, '%Y-%m') AS mes
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.5) AS valor
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9) AS p90
FROM hecho_incidente AS inc
WHERE
    inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01'
GROUP BY STRFTIME(inc.FechaResolucion, '%Y-%m');
