-- Propósito : calcula a mano K6, el backlog del 31 de mayo de 2016 por tramo de antigüedad.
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

, Tramos AS (
    SELECT
        tra.Tramo
        , tra.DiasDesde
        , tra.DiasHasta
    FROM (
        VALUES
        ('0 a 1 días', 0, 1)
        , ('2 a 7 días', 2, 7)
        , ('8 a 30 días', 8, 30)
        , ('Más de 30 días', 31, 100000)
    ) AS tra (Tramo, DiasDesde, DiasHasta)
)

SELECT
    trm.Tramo AS tramo_antiguedad
    , COUNT(bkl.NumeroIncidente) AS valor
FROM Backlog AS bkl
INNER JOIN Tramos AS trm
    ON bkl.Dias BETWEEN trm.DiasDesde AND trm.DiasHasta
GROUP BY trm.Tramo;
