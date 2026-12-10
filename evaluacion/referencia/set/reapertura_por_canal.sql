-- Propósito : calcula a mano la tasa de reapertura por canal sobre todo el dato.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila por canal con resueltos: tasa de reapertura, reabiertos y resueltos; solo lectura.

SELECT
    can.NombreCanal AS canal
    , AVG(CASE WHEN inc.CantidadReaperturas > 0 THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CantidadReaperturas > 0 THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY can.NombreCanal;
