-- Propósito : calcula a mano el % del tiempo en espera por prioridad sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: porcentaje del tiempo en espera y sus dos sumas; solo lectura.

SELECT
    pri.NombrePrioridad AS prioridad
    , SUM(CAST(inc.HorasEnEspera AS DOUBLE)) / SUM(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    , SUM(inc.HorasEnEspera) AS numerador
    , SUM(inc.HorasAResolucion) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY pri.NombrePrioridad;
