-- Propósito : calcula a mano los incidentes críticos fuera de SLA por grupo final.
-- Entradas  : hecho_incidente, dim_grupo y dim_prioridad del producto gold.
-- Salidas   : una fila por grupo con resueltos críticos: incidentes fuera de SLA; solo lectura.

SELECT
    grp.NombreGrupo AS grupo
    , SUM(CASE WHEN inc.CumpleSla THEN 0 ELSE 1 END) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_grupo AS grp
    ON inc.IdGrupo = grp.IdGrupo
INNER JOIN dim_prioridad AS pri
    ON inc.IdPrioridad = pri.IdPrioridad
WHERE
    inc.FechaResolucion IS NOT NULL
    AND pri.NivelPrioridad = 1
GROUP BY grp.NombreGrupo;
