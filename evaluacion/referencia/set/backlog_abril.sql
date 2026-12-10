-- Propósito : calcula a mano el backlog al cierre del 30 de abril de 2016.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila: incidentes abiertos y sin resolver; solo lectura.

SELECT COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
-- Sin resolución, el fin es el cierre; sin ninguno, el incidente sigue abierto.
WHERE
    inc.FechaApertura < TIMESTAMP '2016-05-01'
    AND COALESCE(inc.FechaResolucion, inc.FechaCierre, TIMESTAMP '9999-12-31') >= TIMESTAMP '2016-05-01';
