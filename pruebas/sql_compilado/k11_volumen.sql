-- Propósito : guarda el SQL que el compilador emite para k11_volumen.
-- Entradas  : el producto gold; parámetros: $1 = 2016-04-01.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT
    can.NombreCanal AS canal
    , COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE fec.Fecha >= $1
GROUP BY ALL
ORDER BY
    valor DESC
    , canal ASC;
