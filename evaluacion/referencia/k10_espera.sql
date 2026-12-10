-- Propósito : calcula a mano K10 por prioridad, sobre todo el dato.
-- Entradas  : hecho_incidente y dim_prioridad del producto gold.
-- Salidas   : una fila por prioridad: porcentaje del tiempo en espera y sus dos sumas; solo lectura.

WITH Horas AS (
    SELECT
        inc.IdPrioridad
        , SUM(inc.HorasEnEspera) AS Espera
        , SUM(inc.HorasAResolucion) AS Total
    FROM hecho_incidente AS inc
    WHERE inc.FechaResolucion IS NOT NULL
    GROUP BY inc.IdPrioridad
)

SELECT
    pri.NombrePrioridad AS prioridad
    , CAST(hor.Espera AS DOUBLE) / CAST(hor.Total AS DOUBLE) AS valor
    , hor.Espera AS numerador
    , hor.Total AS denominador
FROM Horas AS hor
INNER JOIN dim_prioridad AS pri
    ON hor.IdPrioridad = pri.IdPrioridad;
