-- Propósito : guarda el SQL que el compilador emite para k07_reasignaciones.
-- Entradas  : el producto gold; parámetros: ninguno.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    cat.NombreCategoria AS categoria
    , SUM(inc.CantidadReasignaciones) / NULLIF(COUNT(*), 0) AS valor
    , SUM(inc.CantidadReasignaciones) AS numerador
    , COUNT(*) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_categoria AS cat
    ON inc.IdCategoria = cat.IdCategoria
GROUP BY ALL
ORDER BY
    valor DESC
    , categoria ASC;
