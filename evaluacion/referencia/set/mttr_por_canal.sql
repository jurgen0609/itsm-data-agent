-- Propósito : calcula a mano el MTTR por canal sobre todo el dato.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila por canal con resueltos: promedio de horas a resolución; solo lectura.

SELECT
    can.NombreCanal AS canal
    , SUM(CAST(inc.HorasAResolucion AS DOUBLE)) / COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY can.NombreCanal;
