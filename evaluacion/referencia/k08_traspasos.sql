-- Propósito : calcula a mano K8 por grupo origen y destino, de lo resuelto de marzo a mayo de 2016.
-- Entradas  : hecho_transicion, hecho_incidente y dim_grupo del producto gold.
-- Salidas   : una fila por par de grupos: traspasos y cambios que tocan «Sin grupo»; solo lectura.

SELECT
    ori.NombreGrupo AS grupo_origen
    , des.NombreGrupo AS grupo_destino
    , SUM(CASE WHEN ori.EsSinDato OR des.EsSinDato THEN 0 ELSE 1 END) AS valor
    , SUM(CASE WHEN ori.EsSinDato OR des.EsSinDato THEN 1 ELSE 0 END) AS cambios_sin_grupo
FROM hecho_transicion AS tra
INNER JOIN hecho_incidente AS inc
    ON tra.NumeroIncidente = inc.NumeroIncidente
INNER JOIN dim_grupo AS ori
    ON tra.IdGrupoAnterior = ori.IdGrupo
INNER JOIN dim_grupo AS des
    ON tra.IdGrupo = des.IdGrupo
-- Solo cuenta un evento que cambia de grupo.
WHERE
    tra.IdGrupo <> tra.IdGrupoAnterior
    AND inc.FechaResolucion >= TIMESTAMP '2016-03-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-06-01'
GROUP BY
    ori.NombreGrupo
    , des.NombreGrupo;
