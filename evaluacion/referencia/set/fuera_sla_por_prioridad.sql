-- Propósito : calcula a mano los incidentes fuera de SLA por prioridad sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: incidentes resueltos fuera de SLA; solo lectura.

SELECT
    pri.NombrePrioridad AS prioridad
    , SUM(CASE WHEN inc.CumpleSla THEN 0 ELSE 1 END) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY pri.NombrePrioridad;
