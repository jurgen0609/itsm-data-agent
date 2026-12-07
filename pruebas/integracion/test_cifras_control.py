"""Pruebas de la regla de arranque: el producto descargado cuadra con su huella y sus 9 cifras.

Entradas  : ``config/producto.toml``, ``datos/<versión>/manifiesto.json`` y ``datos/gold.duckdb``,
            que deja ``herramientas/descargar_gold.py``; ``herramientas/sql/cifras_control.sql``.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    TABLA_PRODUCTO,
    calcular_sha256,
    leer_manifiesto,
    leer_producto,
)

RUTA_CIFRAS = Path(__file__).resolve().parents[2] / "herramientas" / "sql" / "cifras_control.sql"
# Sección 2 de la spec: los valores que el reporte de P1 publica para la carga completa.
CIFRAS_SPEC = {
    "eventos_raw": Decimal("141712"),
    "eventos_transicion": Decimal("141702"),
    "incidentes": Decimal("24918"),
    "incidentes_resueltos": Decimal("24905"),
    "incidentes_en_sla": Decimal("15803"),
    "mediana_horas_resolucion": Decimal("16.08"),
    "promedio_horas_resolucion": Decimal("167.28"),
    "incidentes_reabiertos": Decimal("275"),
    "suma_reasignaciones": Decimal("23414"),
}

producto = leer_producto(RUTA_CONFIGURACION)
ruta_manifiesto = CARPETA_DATOS / producto.version / NOMBRE_MANIFIESTO
ruta_base = CARPETA_DATOS / NOMBRE_BASE
pytestmark = pytest.mark.skipif(
    not (ruta_manifiesto.is_file() and ruta_base.is_file()),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)


@pytest.fixture(scope="module")
def manifiesto() -> dict:
    return leer_manifiesto(ruta_manifiesto.read_bytes())


@pytest.fixture(scope="module")
def cifras_duckdb() -> dict[str, Decimal]:
    with duckdb.connect(str(ruta_base), read_only=True) as conexion:
        cursor = conexion.execute(RUTA_CIFRAS.read_text(encoding="utf-8"))
        columnas = [descripcion[0] for descripcion in cursor.description]
        return dict(zip(columnas, cursor.fetchone(), strict=True))


def test_el_manifiesto_local_tiene_la_huella_fijada():
    assert calcular_sha256(ruta_manifiesto.read_bytes()) == producto.sha256_manifiesto


def test_la_base_se_armo_con_la_version_y_la_huella_fijadas():
    with duckdb.connect(str(ruta_base), read_only=True) as conexion:
        fila = conexion.execute(f"SELECT * FROM {TABLA_PRODUCTO};").fetchone()  # noqa: S608
    assert fila == (producto.version, producto.sha256_manifiesto)


def test_cada_tabla_tiene_las_filas_del_manifiesto(manifiesto):
    with duckdb.connect(str(ruta_base), read_only=True) as conexion:
        filas = {
            tabla["nombre"]: conexion.execute(
                f'SELECT COUNT(*) FROM "{tabla["nombre"]}";'  # noqa: S608
            ).fetchone()[0]
            for tabla in manifiesto["tablas"]
        }
    assert filas == {tabla["nombre"]: tabla["filas"] for tabla in manifiesto["tablas"]}


def test_las_9_cifras_en_duckdb_son_las_de_la_spec(cifras_duckdb):
    assert cifras_duckdb == CIFRAS_SPEC


def test_las_9_cifras_en_duckdb_son_las_del_manifiesto(manifiesto, cifras_duckdb):
    esperadas = {
        cifra["codigo"]: Decimal(cifra["valor"]) for cifra in manifiesto["cifras_control"]
    }
    assert cifras_duckdb == esperadas
