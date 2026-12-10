-- Propósito : calcula a mano K9 por trimestre de resolución, sobre todo el dato.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila por trimestre: tasa de reapertura, reabiertos y resueltos; solo lectura.

SELECT
    STRFTIME(inc.FechaResolucion, '%Y') || '-T' || QUARTER(inc.FechaResolucion) AS trimestre
    , AVG(CASE WHEN inc.CantidadReaperturas > 0 THEN 1.0 ELSE 0.0 END) AS valor
    , SUM(CASE WHEN inc.CantidadReaperturas > 0 THEN 1 ELSE 0 END) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY STRFTIME(inc.FechaResolucion, '%Y') || '-T' || QUARTER(inc.FechaResolucion);
