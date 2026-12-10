-- Propósito : calcula a mano K8 por grupo origen y destino, de marzo a mayo de 2016 por fecha del evento.
-- Entradas  : hecho_transicion y dim_grupo del producto gold.
-- Salidas   : una fila por par de grupos: traspasos y cambios que tocan «Sin grupo»; solo lectura.

SELECT
    ori.NombreGrupo AS grupo_origen
    , des.NombreGrupo AS grupo_destino
    , SUM(CASE WHEN ori.EsSinDato OR des.EsSinDato THEN 0 ELSE 1 END) AS valor
    , SUM(CASE WHEN ori.EsSinDato OR des.EsSinDato THEN 1 ELSE 0 END) AS cambios_sin_grupo
FROM hecho_transicion AS tra
INNER JOIN dim_grupo AS ori
    ON tra.IdGrupoAnterior = ori.IdGrupo
INNER JOIN dim_grupo AS des
    ON tra.IdGrupo = des.IdGrupo
-- Solo cuenta un evento que cambia de grupo.
WHERE
    tra.IdGrupo <> tra.IdGrupoAnterior
    AND tra.FechaEvento >= TIMESTAMP '2016-03-01'
    AND tra.FechaEvento < TIMESTAMP '2016-06-01'
GROUP BY
    ori.NombreGrupo
    , des.NombreGrupo;
