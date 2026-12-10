-- Propósito : calcula a mano K1 por prioridad, de marzo a mayo de 2016 por fecha de resolución.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: porcentaje en SLA, resueltos en SLA y resueltos; solo lectura.

SELECT
    pri.NombrePrioridad AS prioridad
    , AVG(CASE WHEN inc.CumpleSla THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CumpleSla THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01'
GROUP BY pri.NombrePrioridad;
