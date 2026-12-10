-- Propósito : calcula a mano K5 por prioridad al cierre del 31 de mayo de 2016.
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
    inc.FechaApertura < TIMESTAMP '2016-06-01'
    AND (
        inc.FechaResolucion >= TIMESTAMP '2016-06-01'
        OR (
            inc.FechaResolucion IS NULL
            AND (inc.FechaCierre IS NULL OR inc.FechaCierre >= TIMESTAMP '2016-06-01')
        )
    )
GROUP BY pri.NombrePrioridad;
