-- Propósito : calcula a mano el % del tiempo en espera del Group 70 en abril de 2016.
-- Entradas  : hecho_incidente y dim_grupo del producto gold.
-- Salidas   : una fila: porcentaje del tiempo en espera y sus dos sumas; solo lectura.

SELECT
    SUM(CAST(inc.HorasEnEspera AS DOUBLE)) / SUM(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    , SUM(inc.HorasEnEspera) AS numerador
    , SUM(inc.HorasAResolucion) AS denominador
FROM hecho_incidente AS inc
INNER JOIN dim_grupo AS grp
    ON inc.IdGrupo = grp.IdGrupo
WHERE
    grp.NombreGrupo = 'Group 70'
    AND inc.FechaResolucion >= TIMESTAMP '2016-04-01'
    AND inc.FechaResolucion < TIMESTAMP '2016-05-01';
