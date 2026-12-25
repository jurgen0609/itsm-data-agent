"""Pruebas del validador del catálogo y de lo que el compilador rechaza antes de generar SQL.

Entradas  : el catálogo de ``semantica/`` y miembros simulados; no leen el producto gold.
Salidas   : ninguna.
"""

from datetime import date

import pytest
import yaml

from semantica.catalogo import (
    RUTA_DIMENSIONES,
    RUTA_METRICAS,
    CatalogoInvalidoError,
    cargar_catalogo,
)
from semantica.compilador import Consulta, ConsultaInvalidaError, compilar

CORTE = date(2016, 5, 31)
MIEMBROS = {
    "prioridad": ("1 - Critical", "2 - High"),
    "grupo": ("Group 70", "Sin grupo"),
    "grupo_origen": ("Group 20",),
    "estado": ("Active",),
    "tramo_antiguedad": ("0 a 1 días", "Más de 30 días"),
}
CATALOGO = cargar_catalogo()


def test_el_catalogo_tiene_las_11_metricas_y_las_9_cifras():
    assert list(CATALOGO.metricas) == [f"K{numero}" for numero in range(1, 12)]
    assert len(CATALOGO.cifras) == 9


def test_cada_razon_declara_numerador_y_denominador():
    razones = [m for m in CATALOGO.metricas.values() if m["tipo"] == "razon"]
    assert [m["id"] for m in razones] == ["K1", "K7", "K9", "K10"]
    assert all({"numerador", "denominador"} <= set(m["componentes"]) for m in razones)


def test_cada_metrica_abre_una_pagina_de_p1_con_page_name():
    paginas = {metrica["pagina"] for metrica in CATALOGO.metricas.values()}
    assert paginas <= set(CATALOGO.reporte["paginas"]) == {f"p{n}" for n in range(1, 7)}
    for pagina in CATALOGO.reporte["paginas"]:
        enlace = CATALOGO.enlace(pagina)
        assert enlace.startswith("https://app.powerbi.com/view?r=")
        assert enlace.endswith(f"&pageName={pagina}")


@pytest.mark.parametrize(
    ("anterior", "nuevo", "mensaje"),
    [
        ("pagina: p2", "pagina: p9", "Página inválida"),
        ("advertencias: [meta_sla]", "advertencias: [otra]", "Advertencia inválida"),
        ("roles_fecha: [resolucion]\n", "roles_fecha: [cierre]\n", "Rol de fecha inválido"),
        ("componente: denominador", "componente: otro", "Componente inválido"),
        ("metrica: K11", "metrica: K12", "Métrica inválida"),
        ("      p90: {es:", "      p99: {es:", "Etiquetas inválidas"),
        ("numerador: {es: reasignaciones, en: reassignments}", "numerador: {es: x}", "falta en"),
    ],
)
def test_una_referencia_inexistente_invalida_el_catalogo(tmp_path, anterior, nuevo, mensaje):
    ruta = tmp_path / "metricas.yaml"
    texto = RUTA_METRICAS.read_text(encoding="utf-8")
    assert anterior in texto
    ruta.write_text(texto.replace(anterior, nuevo, 1), encoding="utf-8")
    with pytest.raises(CatalogoInvalidoError, match=mensaje):
        cargar_catalogo(ruta, RUTA_DIMENSIONES)


def test_una_metrica_con_una_dimension_de_otro_hecho_invalida_el_catalogo(tmp_path):
    contenido = yaml.safe_load(RUTA_METRICAS.read_text(encoding="utf-8"))
    contenido["metricas"][0]["dimensiones"] = ["estado"]
    ruta = tmp_path / "metricas.yaml"
    ruta.write_text(yaml.safe_dump(contenido, allow_unicode=True), encoding="utf-8")
    with pytest.raises(CatalogoInvalidoError, match="no llega al hecho"):
        cargar_catalogo(ruta, RUTA_DIMENSIONES)


@pytest.mark.parametrize(
    ("consulta", "mensaje"),
    [
        (Consulta("K12"), "Métrica inválida"),
        (Consulta("K1", ("estado",)), "Dimensión inválida"),
        (Consulta("K1", filtros={"color": ("rojo",)}), "Dimensión inválida"),
        (Consulta("K1", ("prioridad", "prioridad")), "Agrupación inválida"),
        (Consulta("K1", filtros={"grupo": ("Group 999",)}), "Miembro inválido"),
        (Consulta("K1", filtros={"grupo": ()}), "no trae ningún miembro"),
        (Consulta("K1", filtros={"mes": ("2016-03",)}), "se filtra con el período"),
        (Consulta("K8", rol_fecha="apertura"), "Rol de fecha inválido"),
        (Consulta("K1", fecha_corte=CORTE), "no admite fecha de corte"),
        (Consulta("K1", desde=CORTE, hasta=date(2016, 3, 1)), "Período inválido"),
        (Consulta("K5"), "exige una fecha de corte"),
        (Consulta("K6", desde=CORTE, fecha_corte=CORTE), "no admite período"),
        (Consulta("K5", ("mes",), fecha_corte=CORTE), "Dimensión inválida"),
        (Consulta("K1", ("grupo",), orden="peor"), "Orden inválido"),
    ],
)
def test_lo_que_el_catalogo_no_declara_falla_antes_del_sql(consulta, mensaje):
    with pytest.raises(ConsultaInvalidaError, match=mensaje):
        compilar(CATALOGO, MIEMBROS, consulta)


def test_un_miembro_mal_escrito_sugiere_el_parecido():
    consulta = Consulta("K1", filtros={"grupo": ("group 70",)})
    with pytest.raises(ConsultaInvalidaError, match="Parecidos: Group 70"):
        compilar(CATALOGO, MIEMBROS, consulta)


def test_los_valores_viajan_como_parametros_y_no_en_el_texto():
    consulta = Consulta(
        "K1",
        filtros={"grupo": ("Sin grupo", "Group 70")},
        desde=date(2016, 3, 1),
        hasta=CORTE,
    )
    compilado = compilar(CATALOGO, MIEMBROS, consulta)
    assert compilado.parametros == (date(2016, 3, 1), CORTE, "Group 70", "Sin grupo")
    assert "Group 70" not in compilado.sql
    assert "2016" not in compilado.sql
    assert compilado.filtros == (("grupo", ("Group 70", "Sin grupo")),)


def test_sin_periodo_la_respuesta_avisa_la_concentracion():
    compilado = compilar(CATALOGO, MIEMBROS, Consulta("K1"))
    assert compilado.advertencias == ("meta_sla", "concentracion", "fuera_del_reporte")
    assert compilado.desde is None


def test_una_serie_por_mes_sin_periodo_muestra_marzo_a_mayo_y_lo_avisa():
    compilado = compilar(CATALOGO, MIEMBROS, Consulta("K11", ("mes",)))
    assert (compilado.desde, compilado.hasta) == (date(2016, 3, 1), CORTE)
    assert compilado.advertencias == ("serie_representativa",)


@pytest.mark.parametrize(
    ("consulta", "avisa"),
    [
        (Consulta("K11", desde=date(2017, 1, 1), hasta=date(2017, 1, 31)), True),
        (Consulta("K11", desde=date(2016, 4, 1)), True),
        (Consulta("K11", hasta=CORTE), True),
        (Consulta("K11", desde=date(2016, 2, 29), hasta=CORTE), True),
        (Consulta("K11", desde=date(2016, 3, 1), hasta=CORTE), False),
        (Consulta("K11", desde=date(2016, 4, 1), hasta=date(2016, 4, 30)), False),
        (Consulta("K5", fecha_corte=CORTE), False),
        (Consulta("K5", fecha_corte=date(2016, 6, 1)), True),
    ],
)
def test_avisa_si_las_fechas_salen_de_las_que_muestra_el_reporte(consulta, avisa):
    compilado = compilar(CATALOGO, MIEMBROS, consulta)
    assert ("fuera_del_reporte" in compilado.advertencias) == avisa


def test_los_traspasos_llegan_a_la_resolucion_por_el_incidente():
    sin_periodo = compilar(CATALOGO, MIEMBROS, Consulta("K8"))
    assert "INNER JOIN hecho_incidente AS inc" in sin_periodo.sql
    assert "inc.FechaResolucion IS NOT NULL" in sin_periodo.sql
    assert "dim_fecha" not in sin_periodo.sql
    con_periodo = compilar(CATALOGO, MIEMBROS, Consulta("K8", desde=date(2016, 3, 1), hasta=CORTE))
    assert "ON inc.IdFechaResolucion = fec.IdFecha" in con_periodo.sql


def test_la_antiguedad_agrupa_por_tramo_aunque_no_se_pida():
    compilado = compilar(CATALOGO, MIEMBROS, Consulta("K6", fecha_corte=CORTE))
    assert compilado.agrupacion == ("tramo_antiguedad",)
    assert compilado.parametros == (CORTE,)


def test_el_orden_natural_es_el_de_siempre_y_el_pedido_ordena_por_valor():
    natural = compilar(CATALOGO, MIEMBROS, Consulta("K1", ("grupo",)))
    assert natural.sql.endswith("ORDER BY\n    valor DESC\n    , grupo ASC;")
    menor = compilar(CATALOGO, MIEMBROS, Consulta("K1", ("grupo",), orden="menor_a_mayor"))
    assert menor.sql.endswith("ORDER BY\n    valor ASC NULLS LAST\n    , grupo ASC;")
    assert menor.sql.removesuffix(menor.sql.split("ORDER BY")[-1]) == natural.sql.removesuffix(
        natural.sql.split("ORDER BY")[-1]
    )


def test_el_orden_pedido_deja_el_natural_como_desempate():
    compilado = compilar(CATALOGO, MIEMBROS, Consulta("K1", ("prioridad",), orden="mayor_a_menor"))
    assert compilado.sql.endswith(
        "ORDER BY\n    valor DESC NULLS LAST\n    , MIN(pri.NivelPrioridad) ASC;"
    )


def test_cada_componente_que_no_es_el_valor_tiene_etiqueta_en_los_dos_idiomas():
    for metrica in CATALOGO.metricas.values():
        otros = set(metrica["componentes"]) - {"valor"}
        assert set(metrica.get("etiquetas", {})) == otros
        assert all(set(textos) == {"es", "en"} for textos in metrica.get("etiquetas", {}).values())
