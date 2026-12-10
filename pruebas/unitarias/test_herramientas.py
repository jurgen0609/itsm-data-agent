"""Pruebas de los esquemas de las herramientas, la búsqueda de miembros y la regla de las cifras.

Entradas  : el catálogo de ``semantica/`` y miembros simulados; no leen el producto gold.
Salidas   : ninguna.
"""

from datetime import date
from decimal import Decimal

import pytest

from agente.arranque import DatosAgente, cifras_distintas
from agente.herramientas import (
    a_json,
    buscar_miembros,
    consulta_desde_entrada,
    definir_herramientas,
)
from semantica.catalogo import cargar_catalogo
from semantica.compilador import ConsultaInvalidaError

CATALOGO = cargar_catalogo()
MIEMBROS = {
    "prioridad": ("1 - Critical", "2 - High", "3 - Moderate", "4 - Low"),
    "grupo": ("Group 7", "Group 70", "Group 39", "Sin grupo"),
    "canal": ("Email", "Phone", "Self service"),
}
DATOS = DatosAgente(None, CATALOGO, MIEMBROS, None, {}, {}, date(2016, 2, 29))
DEFINICIONES = definir_herramientas(DATOS, 50)


def recorrer_objetos(esquema):
    if isinstance(esquema, dict):
        if esquema.get("type") == "object":
            yield esquema
        for valor in esquema.values():
            yield from recorrer_objetos(valor)
    elif isinstance(esquema, list):
        for valor in esquema:
            yield from recorrer_objetos(valor)


def test_son_4_herramientas_strict_ordenadas_por_nombre():
    nombres = [definicion["name"] for definicion in DEFINICIONES]
    assert (
        nombres
        == sorted(nombres)
        == [
            "buscar_valor_dimension",
            "consultar_metrica",
            "estado_del_dato",
            "listar_metricas",
        ]
    )
    assert all(definicion["strict"] is True for definicion in DEFINICIONES)


def test_cada_objeto_del_esquema_es_cerrado_y_exige_todos_sus_campos():
    objetos = list(recorrer_objetos([d["input_schema"] for d in DEFINICIONES]))
    assert len(objetos) == 5
    for objeto in objetos:
        assert objeto["additionalProperties"] is False
        assert objeto["required"] == sorted(objeto["properties"])


def test_metricas_dimensiones_y_orden_van_como_enum_del_catalogo():
    consultar = next(d for d in DEFINICIONES if d["name"] == "consultar_metrica")
    propiedades = consultar["input_schema"]["properties"]
    assert propiedades["metrica"]["enum"] == [f"K{n}" for n in range(1, 12)]
    assert propiedades["agrupacion"]["items"]["enum"] == list(CATALOGO.dimensiones)
    assert propiedades["orden"]["enum"] == ["natural", "mayor_a_menor", "menor_a_mayor"]
    filtro = propiedades["filtros"]["items"]["properties"]
    assert filtro["dimension"]["enum"] == list(MIEMBROS)
    assert "enum" not in filtro["miembros"]["items"]


def test_las_definiciones_se_serializan_igual_cada_vez():
    assert a_json(definir_herramientas(DATOS, 50)) == a_json(DEFINICIONES)


# Sin traducción: «alta» o «teléfono» no se parecen a «High» o «Phone». Esas dimensiones son
# chicas y sus miembros van literales en el prompt.
@pytest.mark.parametrize(
    ("dimension", "texto", "primero"),
    [
        ("grupo", "grupo 70", "Group 70"),
        ("grupo", "Group 7", "Group 7"),
        ("prioridad", "crítica", "1 - Critical"),
    ],
)
def test_la_busqueda_pone_primero_el_miembro_que_se_pidio(dimension, texto, primero):
    assert buscar_miembros(MIEMBROS[dimension], texto)[0] == primero


def test_la_busqueda_devuelve_10_candidatos_como_maximo():
    miembros = tuple(f"Group {numero}" for numero in range(1, 80))
    assert len(buscar_miembros(miembros, "group")) == 10


def test_la_entrada_del_modelo_se_convierte_en_consulta():
    consulta = consulta_desde_entrada(
        {
            "metrica": "K5",
            "agrupacion": ["prioridad"],
            "filtros": [{"dimension": "grupo", "miembros": ["Group 70"]}],
            "rol_fecha": None,
            "desde": None,
            "hasta": None,
            "fecha_corte": "2016-05-31",
            "orden": "menor_a_mayor",
        }
    )
    assert consulta.filtros == {"grupo": ("Group 70",)}
    assert consulta.fecha_corte == date(2016, 5, 31)
    assert consulta.orden == "menor_a_mayor"


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"desde": "31/05/2016"}, "Fecha inválida en desde"),
        (
            {"filtros": [{"dimension": "grupo", "miembros": ["a"]}] * 2},
            "Filtro repetido: grupo",
        ),
    ],
)
def test_una_entrada_mal_formada_falla_antes_del_compilador(cambio, mensaje):
    with pytest.raises(ConsultaInvalidaError, match=mensaje):
        consulta_desde_entrada({"metrica": "K1", **cambio})


def test_las_cifras_que_no_cuadran_se_nombran():
    manifiesto = {"cifras_control": [{"codigo": "incidentes", "valor": "24918"}]}
    assert cifras_distintas({"incidentes": Decimal("24918.00")}, manifiesto) == []
    assert cifras_distintas({"incidentes": Decimal("24917")}, manifiesto) == ["incidentes"]
    assert cifras_distintas({}, manifiesto) == ["incidentes"]
