-- Propósito : guarda el SQL que el compilador emite para cifras_del_dato.
-- Entradas  : el producto gold; parámetros: ninguno.
-- Salidas   : las filas de la consulta; solo lectura.
-- Ejecución : archivo generado con .venv/Scripts/python -m herramientas.generar_sql_compilado.

WITH EventosRaw1 AS (
    SELECT COUNT(tra.IdEvento) AS valor
    FROM hecho_transicion AS tra
)

, EventosRaw2 AS (
    SELECT COUNT(DISTINCT cua.IdEvento) AS valor
    FROM calidad_cuarentena AS cua
)

, EventosTransicion AS (
    SELECT COUNT(tra.IdEvento) AS valor
    FROM hecho_transicion AS tra
)

, Incidentes AS (
    SELECT COUNT(inc.NumeroIncidente) AS valor
    FROM hecho_incidente AS inc
)

, IncidentesResueltos AS (
    SELECT COUNT(*) AS valor
    FROM hecho_incidente AS inc
    WHERE inc.FechaResolucion IS NOT NULL
)

, IncidentesEnSla AS (
    SELECT COUNT_IF(inc.CumpleSla) AS valor
    FROM hecho_incidente AS inc
)

, MedianaHorasResolucion AS (
    SELECT MEDIAN(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    FROM hecho_incidente AS inc
    WHERE inc.FechaResolucion IS NOT NULL
)

, PromedioHorasResolucion AS (
    SELECT AVG(inc.HorasAResolucion) AS valor
    FROM hecho_incidente AS inc
    WHERE inc.FechaResolucion IS NOT NULL
)

, IncidentesReabiertos AS (
    SELECT COUNT_IF(inc.CantidadReaperturas > 0) AS valor
    FROM hecho_incidente AS inc
    WHERE inc.FechaResolucion IS NOT NULL
)

, SumaReasignaciones AS (
    SELECT SUM(inc.CantidadReasignaciones) AS valor
    FROM hecho_incidente AS inc
)

SELECT
    CAST(EventosRaw1.valor + EventosRaw2.valor AS DECIMAL(18, 2)) AS eventos_raw
    , CAST(EventosTransicion.valor AS DECIMAL(18, 2)) AS eventos_transicion
    , CAST(Incidentes.valor AS DECIMAL(18, 2)) AS incidentes
    , CAST(IncidentesResueltos.valor AS DECIMAL(18, 2)) AS incidentes_resueltos
    , CAST(IncidentesEnSla.valor AS DECIMAL(18, 2)) AS incidentes_en_sla
    , CAST(ROUND(MedianaHorasResolucion.valor, 2) AS DECIMAL(18, 2)) AS mediana_horas_resolucion
    , CAST(ROUND(PromedioHorasResolucion.valor, 2) AS DECIMAL(18, 2)) AS promedio_horas_resolucion
    , CAST(IncidentesReabiertos.valor AS DECIMAL(18, 2)) AS incidentes_reabiertos
    , CAST(SumaReasignaciones.valor AS DECIMAL(18, 2)) AS suma_reasignaciones
FROM EventosRaw1
CROSS JOIN EventosRaw2
CROSS JOIN EventosTransicion
CROSS JOIN Incidentes
CROSS JOIN IncidentesResueltos
CROSS JOIN IncidentesEnSla
CROSS JOIN MedianaHorasResolucion
CROSS JOIN PromedioHorasResolucion
CROSS JOIN IncidentesReabiertos
CROSS JOIN SumaReasignaciones;
