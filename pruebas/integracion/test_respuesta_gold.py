"""Pruebas de la respuesta final sobre el producto gold: lo que arma el agente lo califica el set.

Entradas  : ``datos/gold.duckdb`` y su manifiesto, ``evaluacion/preguntas.yaml`` y los SQL de
            referencia.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

import pytest

from agente.arranque import abrir_datos
from agente.herramientas import Herramientas
from agente.presentacion import presentar
from agente.respuesta import armar, numeros_admitidos, revisar_salida
from evaluacion.calificador import Contexto, calificar_pregunta
from evaluacion.conjunto import cargar_conjunto
from herramientas.congelar_set import leer_valores
from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    leer_producto,
)

RUTA_BASE = CARPETA_DATOS / NOMBRE_BASE
RUTA_MANIFIESTO = CARPETA_DATOS / leer_producto(RUTA_CONFIGURACION).version / NOMBRE_MANIFIESTO
pytestmark = pytest.mark.skipif(
    not (RUTA_MANIFIESTO.is_file() and RUTA_BASE.is_file()),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)

FILAS_POR_CONSULTA = 50
CONJUNTO = cargar_conjunto()
SIN_PERIODO = {"rol_fecha": None, "desde": None, "hasta": None, "fecha_corte": None}


@pytest.fixture(scope="module")
def datos():
    abiertos = abrir_datos()
    yield abiertos
    abiertos.conexion.close()


@pytest.fixture(scope="module")
def contexto(datos):
    valores = leer_valores(datos.conexion, CONJUNTO)
    return Contexto(datos.catalogo, datos.miembros, valores, CONJUNTO.marca_testigo)


def pregunta(identificador):
    return next(p for p in CONJUNTO.preguntas if p.id == identificador)


def responder(datos, nombre, entrada, destacar, texto=""):
    herramientas = Herramientas(datos, FILAS_POR_CONSULTA)
    ejecucion = herramientas.ejecutar(nombre, entrada)
    salida = {
        "tipo": "cifra",
        "idioma": "es",
        "citas": [{"id_consulta": ejecucion.consulta.id_consulta, "destacar": destacar}],
        "supuestos": [],
        "texto": texto,
    }
    return salida, armar(salida, herramientas.consultas, len(herramientas.consultas))


def test_n03_califica_y_titula_el_numerador(datos, contexto):
    entrada = {"metrica": "K1", "agrupacion": [], "filtros": [], "orden": "natural"}
    _, armado = responder(datos, "consultar_metrica", {**entrada, **SIN_PERIODO}, "numerador")
    assert calificar_pregunta(contexto, pregunta("N03"), [armado.respuesta]) == ()
    assert presentar(datos.catalogo, armado).startswith("15,790 incidentes en SLA\n")


def test_c01_califica_con_estado_del_dato(datos, contexto):
    _, armado = responder(datos, "estado_del_dato", {}, "eventos_raw")
    assert calificar_pregunta(contexto, pregunta("C01"), [armado.respuesta]) == ()
    assert presentar(datos.catalogo, armado).startswith("Eventos en RAW: 141,712\n")


def test_guardia_sobre_filas_reales(datos):
    entrada = {"metrica": "K1", "agrupacion": [], "filtros": [], "orden": "natural"}
    salida, armado = responder(
        datos, "consultar_metrica", {**entrada, **SIN_PERIODO}, "valor", "Es 99.9 %, no 63.40 %."
    )
    fechas = (datos.primer_dia, datos.catalogo.fin_del_dato)
    admitidos = numeros_admitidos(datos.catalogo, armado.citadas, fechas)
    assert revisar_salida(salida, admitidos) == ["99.9"]
