-- Propósito : calcula a mano K4 del canal Phone, de marzo a mayo de 2016 por fecha de resolución.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila: promedio de horas a resolución; solo lectura.

SELECT SUM(CAST(inc.HorasAResolucion AS DOUBLE)) / COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE
    can.NombreCanal = 'Phone'
    AND inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01';
