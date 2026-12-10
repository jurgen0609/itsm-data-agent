-- Propósito : calcula a mano la tasa de reapertura de marzo a mayo de 2016 por fecha de resolución.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila: tasa de reapertura, reabiertos y resueltos; solo lectura.

SELECT
    AVG(CASE WHEN inc.CantidadReaperturas > 0 THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CantidadReaperturas > 0 THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
WHERE
    inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01';
