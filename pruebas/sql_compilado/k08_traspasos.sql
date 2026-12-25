-- Propósito : guarda el SQL que el compilador emite para k08_traspasos.
-- Entradas  : el producto gold; parámetros: $1 = 2016-03-01, $2 = 2016-05-31.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    gor.NombreGrupo AS grupo_origen
    , gde.NombreGrupo AS grupo_destino
    , COUNT_IF(tra.EsTraspasoGrupo) AS valor
    , COUNT_IF(NOT tra.EsTraspasoGrupo) AS cambios_sin_grupo
FROM hecho_transicion AS tra
INNER JOIN hecho_incidente AS inc
    ON tra.NumeroIncidente = inc.NumeroIncidente
INNER JOIN dim_grupo AS gde
    ON tra.IdGrupo = gde.IdGrupo
INNER JOIN dim_grupo AS gor
    ON tra.IdGrupoAnterior = gor.IdGrupo
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE
    tra.IdGrupo <> tra.IdGrupoAnterior
    AND inc.FechaResolucion IS NOT NULL
    AND fec.Fecha BETWEEN $1 AND $2
GROUP BY ALL
ORDER BY
    valor DESC
    , grupo_origen ASC
    , grupo_destino ASC;
