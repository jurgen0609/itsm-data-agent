-- Propósito : calcula a mano K11 por canal, de los incidentes resueltos desde el 1 de abril de 2016.
-- Entradas  : hecho_incidente y dim_canal del producto gold.
-- Salidas   : una fila por canal: incidentes abiertos cuya resolución cae en el período; solo lectura.

SELECT
    can.NombreCanal AS canal
    , COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
WHERE inc.FechaResolucion >= TIMESTAMP '2016-04-01'
GROUP BY can.NombreCanal;
