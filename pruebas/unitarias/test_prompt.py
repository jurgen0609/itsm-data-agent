"""Pruebas del prompt de sistema: determinista, con la marca del set y las 9 cifras del catálogo.

Entradas  : el catálogo de ``semantica/``, ``evaluacion/preguntas.yaml`` y miembros simulados.
Salidas   : ninguna.
"""

from datetime import date

from agente.arranque import DatosAgente
from agente.herramientas import definir_herramientas
from agente.prompt import MARCA_TESTIGO, calcular_huella, construir_sistema
from evaluacion.conjunto import cargar_conjunto
from semantica.catalogo import cargar_catalogo

CATALOGO = cargar_catalogo()
MIEMBROS = {
    "prioridad": ("1 - Critical", "2 - High", "3 - Moderate", "4 - Low"),
    "categoria": ("Category 1",),
    "subcategoria": ("Subcategory 1",),
    "grupo": ("Group 70", "Sin grupo"),
    "grupo_origen": ("Group 70", "Sin grupo"),
    "grupo_destino": ("Group 70", "Sin grupo"),
    "ubicacion": ("Location 1",),
    "canal": ("Email", "Phone"),
    "estado": ("Active", "Closed"),
    "tramo_antiguedad": ("0 a 1 días", "Más de 30 días"),
}
DATOS = DatosAgente(None, CATALOGO, MIEMBROS, None, {}, {}, date(2016, 2, 29))


def test_el_sistema_sale_igual_byte_a_byte():
    assert construir_sistema(DATOS) == construir_sistema(DATOS)


def test_la_marca_del_prompt_es_la_que_vigila_el_set():
    assert cargar_conjunto().marca_testigo == MARCA_TESTIGO
    assert MARCA_TESTIGO in construir_sistema(DATOS)


def test_las_9_cifras_del_catalogo_van_con_su_herramienta():
    sistema = construir_sistema(DATOS)
    for cifra in CATALOGO.cifras:
        assert f"- {cifra['nombre']['es']}: " in sistema
    assert "Incidentes con made_sla verdadero en el dato: estado_del_dato" in sistema
    assert "Incidentes con fecha de resolución: consultar_metrica con K1" in sistema


def test_cada_metrica_y_cada_dimension_estan_en_el_sistema():
    sistema = construir_sistema(DATOS)
    assert all(f"- {identificador} " in sistema for identificador in CATALOGO.metricas)
    assert all(f"- {nombre} (" in sistema for nombre in CATALOGO.dimensiones)
    assert "1 - Critical, 2 - High, 3 - Moderate, 4 - Low" in sistema


def test_sin_fechas_de_reloj_ni_raya_ni_punto_medio():
    sistema = construir_sistema(DATOS)
    assert str(date.today()) not in sistema
    assert "\u2014" not in sistema
    assert "\u00b7" not in sistema


def test_la_huella_cambia_si_cambia_el_sistema():
    herramientas = definir_herramientas(DATOS, 50)
    sistema = construir_sistema(DATOS)
    huella = calcular_huella(sistema, herramientas, {})
    assert huella == calcular_huella(sistema, herramientas, {})
    assert huella != calcular_huella(sistema + " ", herramientas, {})
