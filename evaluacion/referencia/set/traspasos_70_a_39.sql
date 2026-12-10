-- Propósito : calcula a mano los traspasos del Group 70 al Group 39 sobre todo el dato.
-- Entradas  : hecho_transicion y dim_grupo del producto gold.
-- Salidas   : una fila: traspasos y cambios que tocan «Sin grupo»; solo lectura.

SELECT
    COUNT_IF(NOT ori.EsSinDato AND NOT des.EsSinDato) AS valor
    , COUNT_IF(ori.EsSinDato OR des.EsSinDato) AS cambios_sin_grupo
FROM hecho_transicion AS tra
INNER JOIN dim_grupo AS ori
    ON tra.IdGrupoAnterior = ori.IdGrupo
INNER JOIN dim_grupo AS des
    ON tra.IdGrupo = des.IdGrupo
WHERE
    ori.NombreGrupo = 'Group 70'
    AND des.NombreGrupo = 'Group 39';
