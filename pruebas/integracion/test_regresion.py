"""Pruebas de la regresión grabada: reproduce lo grabado y frena lo vencido o lo distinto.

Entradas  : ``evaluacion/grabaciones/``, ``datos/gold.duckdb`` y la configuración del agente.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

import copy
import json

import pytest

from evaluacion.regresion import (
    DivergenciaError,
    GrabacionVencidaError,
    exigir_vigente,
    listar_grabaciones,
    preparar_entorno,
    repetir_pregunta,
)
from herramientas.descargar_gold import CARPETA_DATOS, NOMBRE_BASE

pytestmark = pytest.mark.skipif(
    not (CARPETA_DATOS / NOMBRE_BASE).is_file(),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)

GRABACION = json.loads(listar_grabaciones()[0].read_text(encoding="utf-8"))
# Una pregunta de cifra: consulta el dato y por eso tiene SQL que comparar.
PREGUNTA = next(p for p, turnos in GRABACION["preguntas"].items() if turnos[0]["consultas"])


@pytest.fixture(scope="module")
def entorno():
    preparado = preparar_entorno()
    yield preparado
    preparado.datos.conexion.close()


@pytest.fixture
def turnos():
    return copy.deepcopy(GRABACION["preguntas"][PREGUNTA])


def test_lo_grabado_se_reproduce(entorno, turnos):
    exigir_vigente(GRABACION, entorno)
    assert repetir_pregunta(PREGUNTA, turnos, entorno) == ()


@pytest.mark.parametrize("campo", ["modelo", "esfuerzo", "huella_set", "huella_prompt"])
def test_una_grabacion_vencida_dice_que_correr(entorno, campo):
    with pytest.raises(GrabacionVencidaError, match="grabar_regresion") as falla:
        exigir_vigente({**GRABACION, campo: "otro"}, entorno)
    assert campo in str(falla.value)


def test_un_sql_distinto_es_divergencia(entorno, turnos):
    turnos[0]["consultas"][0]["SqlEjecutado"] = "SELECT 1;"
    with pytest.raises(DivergenciaError, match="consultas"):
        repetir_pregunta(PREGUNTA, turnos, entorno)


def test_una_llamada_de_menos_es_divergencia(entorno, turnos):
    turnos[0]["llamadas"].pop()
    with pytest.raises(DivergenciaError, match="más llamadas"):
        repetir_pregunta(PREGUNTA, turnos, entorno)


def test_una_llamada_de_mas_es_divergencia(entorno, turnos):
    turnos[-1]["llamadas"].append(turnos[-1]["llamadas"][-1])
    with pytest.raises(DivergenciaError, match="menos llamadas"):
        repetir_pregunta(PREGUNTA, turnos, entorno)
