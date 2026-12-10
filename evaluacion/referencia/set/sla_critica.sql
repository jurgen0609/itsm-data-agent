-- Propósito : calcula a mano el % en SLA de la prioridad 1 - Critical sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila: porcentaje en SLA, resueltos en SLA y resueltos; solo lectura.

SELECT
    AVG(CASE WHEN inc.CumpleSla THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CumpleSla THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaResolucion IS NOT NULL
    AND pri.NivelPrioridad = 1;
