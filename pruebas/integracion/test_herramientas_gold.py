"""Pruebas de la regla de arranque y de las herramientas sobre el producto gold real.

Entradas  : ``datos/gold.duckdb``, el manifiesto de ``datos/<versión>/`` y
            ``config/producto.toml``.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

import json
from decimal import Decimal

import pytest

from agente.arranque import ProductoInvalidoError, abrir_datos
from agente.herramientas import Herramientas
from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    leer_producto,
)

PRODUCTO = leer_producto(RUTA_CONFIGURACION)
pytestmark = pytest.mark.skipif(
    not (CARPETA_DATOS / PRODUCTO.version / NOMBRE_MANIFIESTO).is_file()
    or not (CARPETA_DATOS / NOMBRE_BASE).is_file(),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)
SIN_FILTROS = {"rol_fecha": None, "desde": None, "hasta": None, "fecha_corte": None}


@pytest.fixture(scope="module")
def datos():
    abiertos = abrir_datos()
    yield abiertos
    abiertos.conexion.close()


@pytest.fixture
def herramientas(datos):
    return Herramientas(datos, 50)


def consultar(herramientas, **campos):
    entrada = {"agrupacion": [], "filtros": [], "orden": "natural", **SIN_FILTROS, **campos}
    return herramientas.ejecutar("consultar_metrica", entrada)


def test_el_arranque_cuadra_las_9_cifras_y_lee_los_miembros(datos):
    assert len(datos.cifras) == 9
    assert datos.cifras["incidentes"] == Decimal("24918")
    assert len(datos.miembros["grupo"]) == 79


def test_una_huella_alterada_frena_el_arranque(tmp_path):
    ruta = tmp_path / "producto.toml"
    texto = RUTA_CONFIGURACION.read_text(encoding="utf-8")
    ruta.write_text(texto.replace(PRODUCTO.sha256_manifiesto, "0" * 64), encoding="utf-8")
    with pytest.raises(ProductoInvalidoError, match="Huella inválida"):
        abrir_datos(ruta)


def test_un_producto_ausente_frena_el_arranque(tmp_path):
    with pytest.raises(ProductoInvalidoError, match="Falta el producto"):
        abrir_datos(carpeta=tmp_path)


def test_el_tope_entrega_50_filas_y_dice_cuantas_habia(herramientas):
    ejecucion = consultar(herramientas, metrica="K1", agrupacion=["grupo"])
    contenido = json.loads(ejecucion.contenido)
    # 71 de los 79 grupos tienen incidentes con fecha de resolución, la población de K1.
    todas = herramientas.datos.conexion.execute(ejecucion.sql).fetchall()
    assert (len(contenido["filas"]), contenido["filas_totales"]) == (50, len(todas)) == (50, 71)
    assert contenido["truncado"] is True
    assert len(ejecucion.consulta.filas) == 50


def test_menor_a_mayor_trae_el_peor_grupo_primero(herramientas):
    ejecucion = consultar(herramientas, metrica="K1", agrupacion=["grupo"], orden="menor_a_mayor")
    filas = ejecucion.consulta.filas
    todos = herramientas.datos.conexion.execute(ejecucion.sql).fetchall()
    assert filas[0]["valor"] == min(fila[1] for fila in todos if fila[1] is not None)
    assert [f["valor"] for f in filas] == sorted(f["valor"] for f in filas)


def test_las_consultas_se_numeran_y_quedan_para_citar(herramientas):
    primera = consultar(herramientas, metrica="K11")
    segunda = herramientas.ejecutar("estado_del_dato", {})
    assert (primera.consulta.id_consulta, segunda.consulta.id_consulta) == ("c1", "c2")
    assert set(herramientas.consultas) == {"c1", "c2"}


def test_el_estado_del_dato_cita_las_9_cifras_que_cuadran(herramientas):
    ejecucion = herramientas.ejecutar("estado_del_dato", {})
    contenido = json.loads(ejecucion.contenido)
    assert all(cifra["cuadra"] for cifra in contenido["cifras"])
    assert ejecucion.consulta.cita.filas[0]["eventos_raw"] == Decimal("141712")


def test_un_miembro_inexistente_vuelve_como_error_sin_consulta(herramientas):
    ejecucion = consultar(
        herramientas, metrica="K1", filtros=[{"dimension": "grupo", "miembros": ["grupo 70"]}]
    )
    assert ejecucion.es_error
    assert "Group 70" in json.loads(ejecucion.contenido)["error"]
    assert ejecucion.consulta is None
    assert herramientas.consultas == {}


def test_la_busqueda_resuelve_grupo_70_contra_los_miembros_reales(herramientas):
    ejecucion = herramientas.ejecutar(
        "buscar_valor_dimension", {"dimension": "grupo", "texto": "grupo 70"}
    )
    assert json.loads(ejecucion.contenido)["candidatos"][0] == "Group 70"
