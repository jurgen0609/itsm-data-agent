-- Propósito : calcula a mano el backlog del Group 70 al cierre del 31 de marzo de 2016.
-- Entradas  : hecho_incidente y dim_grupo del producto gold.
-- Salidas   : una fila: incidentes abiertos y sin resolver; solo lectura.

SELECT COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_grupo AS grp
    ON inc.IdGrupo = grp.IdGrupo
-- Sin resolución, el fin es el cierre; sin ninguno, el incidente sigue abierto.
WHERE
    grp.NombreGrupo = 'Group 70'
    AND inc.FechaApertura < TIMESTAMP '2016-04-01'
    AND COALESCE(inc.FechaResolucion, inc.FechaCierre, TIMESTAMP '9999-12-31') >= TIMESTAMP '2016-04-01';
