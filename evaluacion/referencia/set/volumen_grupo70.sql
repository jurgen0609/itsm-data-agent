-- Propósito : calcula a mano los incidentes del Group 70 sobre todo el dato.
-- Entradas  : hecho_incidente y dim_grupo del producto gold.
-- Salidas   : una fila: incidentes; solo lectura.

SELECT COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_grupo AS grp
    ON inc.IdGrupo = grp.IdGrupo
WHERE grp.NombreGrupo = 'Group 70';
