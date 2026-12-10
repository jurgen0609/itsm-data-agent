-- Propósito : calcula a mano los incidentes abiertos en enero de 2017.
-- Entradas  : hecho_incidente del producto gold.
-- Salidas   : una fila: incidentes; solo lectura.

SELECT COUNT(inc.NumeroIncidente) AS valor
FROM hecho_incidente AS inc
WHERE
    inc.FechaApertura >= TIMESTAMP '2017-01-01'
    AND inc.FechaApertura < TIMESTAMP '2017-02-01';
