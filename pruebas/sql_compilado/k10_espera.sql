-- Propósito : guarda el SQL que el compilador emite para k10_espera.
-- Entradas  : el producto gold; parámetros: ninguno.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    pri.NombrePrioridad AS prioridad
    , SUM(inc.HorasEnEspera) / NULLIF(SUM(inc.HorasAResolucion), 0) AS valor
    , SUM(inc.HorasEnEspera) AS numerador
    , SUM(inc.HorasAResolucion) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY ALL
ORDER BY MIN(pri.NivelPrioridad);
