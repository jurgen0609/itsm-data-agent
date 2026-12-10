-- Propósito : calcula a mano los incidentes del canal Phone abiertos por mes, de marzo a mayo de 2016.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila por mes de apertura: incidentes; solo lectura.

SELECT
    STRFTIME(inc.FechaApertura, '%Y-%m') AS mes
    , COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE
    can.NombreCanal = 'Phone'
    AND inc.FechaApertura >= TIMESTAMP '2016-03-01'
    AND inc.FechaApertura < TIMESTAMP '2016-06-01'
GROUP BY STRFTIME(inc.FechaApertura, '%Y-%m');
