-- Propósito : guarda el SQL que el compilador emite para k09_reapertura.
-- Entradas  : el producto gold; parámetros: ninguno.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    CONCAT(fec.Anio, '-T', fec.Trimestre) AS trimestre
    , COUNT_IF(inc.CantidadReaperturas > 0) / NULLIF(COUNT(*), 0) AS valor
    , COUNT_IF(inc.CantidadReaperturas > 0) AS numerador
    , COUNT(*) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE inc.FechaResolucion IS NOT NULL
GROUP BY ALL
ORDER BY trimestre;
