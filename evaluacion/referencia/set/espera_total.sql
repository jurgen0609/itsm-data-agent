-- Propósito : calcula a mano el % del tiempo en espera sobre todo el dato.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila: porcentaje del tiempo en espera y sus dos sumas; solo lectura.

SELECT
    SUM(CAST(inc.HorasEnEspera AS DOUBLE)) / SUM(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    , SUM(inc.HorasEnEspera) AS numerador
    , SUM(inc.HorasAResolucion) AS denominador
FROM hecho_incidente AS inc
WHERE inc.FechaResolucion IS NOT NULL;
