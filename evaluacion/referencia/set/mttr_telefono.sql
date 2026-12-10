-- Propósito : calcula a mano el MTTR del canal Phone sobre todo el dato.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila: promedio de horas a resolución; solo lectura.

SELECT SUM(CAST(inc.HorasAResolucion AS DOUBLE)) / COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE
    inc.FechaResolucion IS NOT NULL
    AND can.NombreCanal = 'Phone';
