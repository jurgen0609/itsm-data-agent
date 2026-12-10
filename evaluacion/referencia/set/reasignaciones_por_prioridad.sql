-- Propósito : calcula a mano las reasignaciones promedio por prioridad sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: reasignaciones por incidente, su suma y los incidentes; solo lectura.

SELECT
    pri.NombrePrioridad AS prioridad
    , AVG(CAST(inc.CantidadReasignaciones AS DOUBLE)) AS valor
    , SUM(inc.CantidadReasignaciones) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
GROUP BY pri.NombrePrioridad;
