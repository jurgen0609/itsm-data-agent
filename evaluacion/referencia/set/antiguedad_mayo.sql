-- Propósito : calcula a mano el backlog del 31 de mayo de 2016 por tramo de antigüedad.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila por tramo de días desde la apertura: incidentes del backlog; solo lectura.

WITH Backlog AS (
    SELECT
        inc.NumeroIncidente
        , DATE '2016-05-31' - CAST(inc.FechaApertura AS DATE) AS Dias
    FROM hecho_incidente AS inc
    WHERE
        inc.FechaApertura < TIMESTAMP '2016-06-01'
        AND COALESCE(inc.FechaResolucion, inc.FechaCierre, TIMESTAMP '9999-12-31') >= TIMESTAMP '2016-06-01'
)

SELECT
    CASE
        WHEN bkl.Dias < 2 THEN '0 a 1 días'
        WHEN bkl.Dias < 8 THEN '2 a 7 días'
        WHEN bkl.Dias < 31 THEN '8 a 30 días'
        ELSE 'Más de 30 días'
    END AS tramo_antiguedad
    , COUNT(bkl.NumeroIncidente) AS valor
FROM Backlog AS bkl
GROUP BY ALL;
