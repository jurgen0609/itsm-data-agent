-- Propósito : calcula a mano el % en SLA de marzo a mayo de 2016 por fecha de resolución.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila: porcentaje en SLA, resueltos en SLA y resueltos; solo lectura.

SELECT
    AVG(CASE WHEN inc.CumpleSla THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CumpleSla THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
WHERE
    inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01';
