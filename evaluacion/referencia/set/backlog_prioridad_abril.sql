-- Propósito : calcula a mano el backlog por prioridad al cierre del 30 de abril de 2016.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: incidentes abiertos y sin resolver; solo lectura.

SELECT
    pri.NombrePrioridad AS prioridad
    , COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
-- Sin resolución, el fin es el cierre; sin ninguno, el incidente sigue abierto.
WHERE
    inc.FechaApertura < TIMESTAMP '2016-05-01'
    AND COALESCE(inc.FechaResolucion, inc.FechaCierre, TIMESTAMP '9999-12-31') >= TIMESTAMP '2016-05-01'
GROUP BY pri.NombrePrioridad;
