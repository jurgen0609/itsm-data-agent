"""Prueba que la galería repite sin API lo que la CLI mostró en la corrida grabada.

Entradas  : la grabación más reciente de ``evaluacion/grabaciones/`` y el producto gold.
Salidas   : ninguna.
"""

import pytest

from evaluacion.regresion import preparar_entorno
from herramientas.generar_vitrina import (
    PREGUNTA_EJEMPLO,
    SELECCION,
    leer_grabacion_reciente,
    repetir_conversacion,
)


@pytest.fixture(scope="module")
def entorno():
    preparado = preparar_entorno()
    yield preparado
    preparado.datos.conexion.close()


def test_la_respuesta_de_ejemplo_es_la_cifra_de_control_con_su_sql(entorno):
    grabacion = leer_grabacion_reciente()
    pantalla = repetir_conversacion(grabacion["preguntas"][PREGUNTA_EJEMPLO], entorno)
    assert pantalla.startswith("> ¿Cuál es la mediana de horas a resolución?")
    assert "\n16.08 horas\n" in pantalla
    assert "MEDIAN(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor" in pantalla


def test_la_seleccion_esta_en_el_set_y_no_se_repite():
    grabacion = leer_grabacion_reciente()
    ids = [destacada.pregunta for destacada in SELECCION]
    assert len(ids) == len(set(ids))
    assert set(ids) <= set(grabacion["preguntas"])
