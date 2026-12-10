"""Verifica el producto gold antes de responder y deja abiertos los datos del agente.

Entradas  : ``config/producto.toml``, ``datos/<versión>/manifiesto.json`` y ``datos/gold.duckdb``,
            que deja ``herramientas/descargar_gold.py``; el catálogo de ``semantica/``.
Salidas   : ``DatosAgente`` con la conexión de solo lectura, el catálogo, los miembros y las 9
            cifras compiladas; ``ProductoInvalidoError`` con el motivo si la huella o una cifra no
            cuadra (regla de arranque con severidad FRENA, spec, sección 2).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    TABLA_PRODUCTO,
    Producto,
    calcular_sha256,
    leer_manifiesto,
    leer_producto,
)
from semantica.catalogo import Catalogo, cargar_catalogo, cargar_miembros
from semantica.compilador import compilar_cifras

DESCARGA = ".venv/Scripts/python -m herramientas.descargar_gold"
CONSULTA_PRIMER_DIA = "SELECT MIN(CAST(FechaApertura AS DATE)) FROM hecho_incidente;"


class ProductoInvalidoError(Exception):
    """El producto gold falta o no cuadra con su huella o con sus 9 cifras."""


@dataclass(frozen=True)
class DatosAgente:
    """Lo que el agente necesita del dato, ya verificado.

    Attributes:
        conexion: conexión de solo lectura a ``gold.duckdb``.
        catalogo: catálogo validado.
        miembros: miembros válidos por dimensión.
        producto: versión y huella fijadas.
        manifiesto: manifiesto del producto.
        cifras: las 9 cifras compiladas desde ``cifras_del_dato``, por código.
        primer_dia: primer día con aperturas.
    """

    conexion: duckdb.DuckDBPyConnection
    catalogo: Catalogo
    miembros: dict[str, tuple[str, ...]]
    producto: Producto
    manifiesto: dict[str, Any]
    cifras: dict[str, Decimal]
    primer_dia: date


def leer_cifras(conexion: duckdb.DuckDBPyConnection, catalogo: Catalogo) -> dict[str, Decimal]:
    """Calcula las cifras del dato con el SQL del compilador.

    Args:
        conexion: conexión al producto gold.
        catalogo: catálogo validado.

    Returns:
        El valor de cada cifra por su código.
    """
    cursor = conexion.execute(compilar_cifras(catalogo).sql)
    columnas = [descripcion[0] for descripcion in cursor.description]
    return dict(zip(columnas, cursor.fetchone(), strict=True))


def cifras_distintas(cifras: dict[str, Decimal], manifiesto: dict[str, Any]) -> list[str]:
    """Compara las cifras calculadas con las que publica el manifiesto.

    Args:
        cifras: cifras calculadas por código.
        manifiesto: manifiesto del producto, con ``cifras_control``.

    Returns:
        Los códigos que no cuadran o que faltan de un lado; vacío si todo cuadra.
    """
    esperadas = {c["codigo"]: Decimal(c["valor"]) for c in manifiesto["cifras_control"]}
    codigos = sorted(set(esperadas) | set(cifras))
    return [codigo for codigo in codigos if cifras.get(codigo) != esperadas.get(codigo)]


def _leer_manifiesto_verificado(producto: Producto, carpeta: Path) -> dict[str, Any]:
    ruta = carpeta / producto.version / NOMBRE_MANIFIESTO
    if not ruta.is_file():
        raise ProductoInvalidoError(f"Falta el producto {producto.version}: correr {DESCARGA}")
    contenido = ruta.read_bytes()
    if calcular_sha256(contenido) != producto.sha256_manifiesto:
        raise ProductoInvalidoError(
            f"Huella inválida en {producto.version}: el manifiesto no es el fijado en la "
            f"configuración; correr {DESCARGA}"
        )
    return leer_manifiesto(contenido)


def _verificar_base(conexion: duckdb.DuckDBPyConnection, producto: Producto) -> None:
    # Tabla fija del producto, no una entrada.
    fila = conexion.execute(f"SELECT * FROM {TABLA_PRODUCTO};").fetchone()  # noqa: S608
    if tuple(fila or ()) != (producto.version, producto.sha256_manifiesto):
        raise ProductoInvalidoError(
            f"Base inválida: {NOMBRE_BASE} no se armó con {producto.version}; correr {DESCARGA}"
        )


def abrir_datos(
    ruta_configuracion: Path = RUTA_CONFIGURACION, carpeta: Path = CARPETA_DATOS
) -> DatosAgente:
    """Verifica el producto y abre sus datos en solo lectura.

    Args:
        ruta_configuracion: archivo con la versión y la huella fijadas.
        carpeta: carpeta con el manifiesto descargado y ``gold.duckdb``.

    Returns:
        Los datos del agente, verificados.

    Raises:
        ProductoInvalidoError: si falta el producto, la huella no coincide o una cifra no cuadra.
    """
    producto = leer_producto(ruta_configuracion)
    manifiesto = _leer_manifiesto_verificado(producto, carpeta)
    ruta_base = carpeta / NOMBRE_BASE
    if not ruta_base.is_file():
        raise ProductoInvalidoError(f"Falta {NOMBRE_BASE}: correr {DESCARGA}")
    conexion = duckdb.connect(str(ruta_base), read_only=True)
    try:
        _verificar_base(conexion, producto)
        catalogo = cargar_catalogo()
        cifras = leer_cifras(conexion, catalogo)
        distintas = cifras_distintas(cifras, manifiesto)
        if distintas:
            raise ProductoInvalidoError(
                f"Cifras de control que no cuadran: {', '.join(distintas)}"
            )
        miembros = cargar_miembros(conexion, catalogo)
        primer_dia = conexion.execute(CONSULTA_PRIMER_DIA).fetchone()[0]
    except ProductoInvalidoError:
        conexion.close()
        raise
    return DatosAgente(conexion, catalogo, miembros, producto, manifiesto, cifras, primer_dia)
