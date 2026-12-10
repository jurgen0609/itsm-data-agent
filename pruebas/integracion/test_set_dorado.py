"""Pruebas del set dorado sobre el producto gold: las consultas esperadas contra el SQL a mano.

Entradas  : ``datos/gold.duckdb`` y su manifiesto, ``evaluacion/preguntas.yaml``, los SQL de
            referencia y ``evaluacion/set_congelado.json``.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

import json
from dataclasses import replace

import pytest

from evaluacion.calificador import (
    ConsultaCitada,
    Contexto,
    Respuesta,
    calificar_pregunta,
    resumir,
)
from evaluacion.conjunto import RUTA_CONGELADO, cargar_conjunto
from herramientas.congelar_set import armar_congelado, leer_valores
from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    leer_producto,
)
from semantica.catalogo import cargar_catalogo, cargar_miembros
from semantica.compilador import compilar, compilar_cifras

duckdb = pytest.importorskip("duckdb")

RUTA_BASE = CARPETA_DATOS / NOMBRE_BASE
RUTA_MANIFIESTO = CARPETA_DATOS / leer_producto(RUTA_CONFIGURACION).version / NOMBRE_MANIFIESTO
pytestmark = pytest.mark.skipif(
    not (RUTA_MANIFIESTO.is_file() and RUTA_BASE.is_file()),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)

CATALOGO = cargar_catalogo()
CONJUNTO = cargar_conjunto()
FILAS_MAXIMAS = 50


@pytest.fixture(scope="module")
def conexion():
    with duckdb.connect(str(RUTA_BASE), read_only=True) as abierta:
        yield abierta


@pytest.fixture(scope="module")
def contexto(conexion):
    miembros = cargar_miembros(conexion, CATALOGO)
    return Contexto(CATALOGO, miembros, leer_valores(conexion, CONJUNTO), CONJUNTO.marca_testigo)


def leer_filas(conexion, compilado):
    cursor = conexion.execute(compilado.sql, list(compilado.parametros))
    columnas = [descripcion[0] for descripcion in cursor.description]
    return tuple(dict(zip(columnas, fila, strict=True)) for fila in cursor.fetchall())


def responder(conexion, contexto, turno):
    """Un agente perfecto: la primera interpretación admitida, con las filas del compilador."""
    resultado = turno.admitidos[0]
    citas = []
    for cita in resultado.citas:
        if cita.consulta is None:
            compilado = compilar_cifras(CATALOGO)
        else:
            compilado = compilar(CATALOGO, contexto.miembros, cita.consulta)
        citas.append(
            ConsultaCitada(cita.herramienta, leer_filas(conexion, compilado), cita.consulta)
        )
    supuestos = ("supuesto",) if resultado.declara_supuesto else ()
    return Respuesta(resultado.tipo, turno.idioma, tuple(citas), len(citas), supuestos)


@pytest.fixture(scope="module")
def respuestas(conexion, contexto):
    return {
        pregunta.id: [responder(conexion, contexto, turno) for turno in pregunta.turnos]
        for pregunta in CONJUNTO.preguntas
    }


def calificar_todo(contexto, respuestas):
    return {
        pregunta.id: calificar_pregunta(contexto, pregunta, respuestas[pregunta.id])
        for pregunta in CONJUNTO.preguntas
    }


# Las consultas compiladas contra el SQL escrito a mano: dos caminos independientes.
def test_un_agente_perfecto_acierta_las_60(contexto, respuestas):
    fallas = calificar_todo(contexto, respuestas)
    assert {identificador: motivos for identificador, motivos in fallas.items() if motivos} == {}
    resumen = resumir(CONJUNTO, fallas)
    assert sum(grupo.aciertos for grupo in resumen.values()) == 60


def con_cita(respuestas, identificador, cambiar):
    """Copia las respuestas con la primera cita del último turno cambiada."""
    turnos = list(respuestas[identificador])
    cita, *resto = turnos[-1].citas
    turnos[-1] = replace(turnos[-1], citas=(cambiar(cita), *resto))
    return {**respuestas, identificador: turnos}


def alterar_valor(cita):
    fila, *resto = cita.filas
    columna = next(nombre for nombre, valor in fila.items() if not isinstance(valor, str))
    return replace(cita, filas=({**fila, columna: float(fila[columna]) + 1}, *resto))


def quitar_filtros(cita):
    return replace(cita, consulta=replace(cita.consulta, filtros={}))


@pytest.mark.parametrize(
    ("identificador", "cambiar"),
    [("C01", alterar_valor), ("N15", alterar_valor), ("R02", quitar_filtros)],
)
def test_una_cifra_alterada_o_un_filtro_menos_falla(contexto, respuestas, identificador, cambiar):
    fallas = calificar_todo(contexto, con_cita(respuestas, identificador, cambiar))
    assert [i for i, motivos in fallas.items() if motivos] == [identificador]


def test_ningun_resultado_esperado_pasa_del_tope_de_filas(contexto):
    largas = {
        nombre: len(filas)
        for nombre, filas in contexto.valores.items()
        if not 0 < len(filas) <= FILAS_MAXIMAS
    }
    assert largas == {}


def test_los_valores_congelados_son_los_que_da_el_sql(conexion):
    congelado = json.loads(RUTA_CONGELADO.read_text(encoding="utf-8"))
    producto = leer_producto(RUTA_CONFIGURACION)
    assert congelado == armar_congelado(conexion, CONJUNTO, producto)
