-- Propósito : guarda el SQL que el compilador emite para k02_fuera_de_sla.
-- Entradas  : el producto gold; parámetros: $1 = 3 - Moderate.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    grp.NombreGrupo AS grupo
    , COUNT_IF(NOT inc.CumpleSla) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_grupo AS grp
    ON inc.IdGrupo = grp.IdGrupo
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaResolucion IS NOT NULL
    AND pri.NombrePrioridad IN ($1)
GROUP BY ALL
ORDER BY
    valor DESC
    , grupo ASC;
