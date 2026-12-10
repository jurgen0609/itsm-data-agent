-- Propósito : calcula a mano K7 por categoría, sobre todo el dato.
-- Entradas  : hecho_incidente y dim_categoria del producto gold.
-- Salidas   : una fila por categoría: reasignaciones por incidente, su suma y los incidentes; solo lectura.

SELECT
    cat.NombreCategoria AS categoria
    , AVG(CAST(inc.CantidadReasignaciones AS DOUBLE)) AS valor
    , SUM(inc.CantidadReasignaciones) AS numerador
    , COUNT(inc.NumeroIncidente) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_categoria AS cat
    ON inc.IdCategoria = cat.IdCategoria
GROUP BY cat.NombreCategoria;
