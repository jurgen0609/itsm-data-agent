-- Propósito : calcula a mano las reasignaciones promedio por prioridad de lo abierto de marzo a mayo de 2016.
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
WHERE
    inc.FechaApertura >= TIMESTAMP '2016-03-01'
    AND inc.FechaApertura < TIMESTAMP '2016-06-01'
GROUP BY pri.NombrePrioridad;
