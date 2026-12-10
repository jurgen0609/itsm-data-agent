-- Propósito : calcula a mano los incidentes de la prioridad 1 - Critical sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila: incidentes; solo lectura.

SELECT COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE pri.NivelPrioridad = 1;
