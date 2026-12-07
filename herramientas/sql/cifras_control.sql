-- Propósito : calcula en DuckDB las 9 cifras de control del producto gold, para compararlas con su
--             manifiesto y con la sección 2 de la spec antes de responder.
-- Entradas  : hecho_transicion, hecho_incidente y calidad_cuarentena de datos/gold.duckdb.
-- Salidas   : una fila, con una columna por cifra nombrada con su código de cfg.cifra_control de P1;
--             solo lectura.

WITH Transiciones AS (
    SELECT COUNT(tra.IdEvento) AS EventosTransicion
    FROM hecho_transicion AS tra
)

-- Un evento puede romper más de una regla: en RAW cuenta una vez, como en el cuadre CC01 de P1.
, Cuarentena AS (
    SELECT COUNT(DISTINCT cua.IdEvento) AS EventosCuarentena
    FROM calidad_cuarentena AS cua
)

, Incidentes AS (
    SELECT
        COUNT(*) AS Incidentes
        , COUNT(inc.FechaResolucion) AS IncidentesResueltos
        , COUNT_IF(inc.CumpleSla) AS IncidentesEnSla
        , MEDIAN(inc.HorasAResolucion) AS MedianaHoras
        , AVG(inc.HorasAResolucion) AS PromedioHoras
        , COUNT_IF(inc.CantidadReaperturas > 0) AS IncidentesReabiertos
        , SUM(inc.CantidadReasignaciones) AS SumaReasignaciones
    FROM hecho_incidente AS inc
)

SELECT
    CAST(tra.EventosTransicion + cua.EventosCuarentena AS DECIMAL(18, 2)) AS eventos_raw
    , CAST(tra.EventosTransicion AS DECIMAL(18, 2)) AS eventos_transicion
    , CAST(inc.Incidentes AS DECIMAL(18, 2)) AS incidentes
    , CAST(inc.IncidentesResueltos AS DECIMAL(18, 2)) AS incidentes_resueltos
    , CAST(inc.IncidentesEnSla AS DECIMAL(18, 2)) AS incidentes_en_sla
    , CAST(ROUND(inc.MedianaHoras, 2) AS DECIMAL(18, 2)) AS mediana_horas_resolucion
    , CAST(ROUND(inc.PromedioHoras, 2) AS DECIMAL(18, 2)) AS promedio_horas_resolucion
    , CAST(inc.IncidentesReabiertos AS DECIMAL(18, 2)) AS incidentes_reabiertos
    , CAST(inc.SumaReasignaciones AS DECIMAL(18, 2)) AS suma_reasignaciones
FROM Transiciones AS tra
CROSS JOIN Cuarentena AS cua
CROSS JOIN Incidentes AS inc;
