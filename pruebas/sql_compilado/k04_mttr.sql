-- Propósito : guarda el SQL que el compilador emite para k04_mttr.
-- Entradas  : el producto gold; parámetros: $1 = 2016-03-01, $2 = 2016-05-31, $3 = Phone.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

SELECT AVG(inc.HorasAResolucion) AS valor
FROM hecho_incidente AS inc
INNER JOIN dim_canal AS can
    ON inc.IdCanal = can.IdCanal
INNER JOIN dim_fecha AS fec
    ON inc.IdFechaResolucion = fec.IdFecha
WHERE
    inc.FechaResolucion IS NOT NULL
    AND fec.Fecha BETWEEN $1 AND $2
    AND can.NombreCanal IN ($3);
