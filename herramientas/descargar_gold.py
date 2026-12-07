"""Descarga el producto gold de P1 con su huella fijada y arma la base DuckDB local del agente.

Entradas  : ``config/producto.toml`` (repositorio, versión y sha256 del manifiesto) y el release de
            GitHub de esa versión: ``manifiesto.json`` y un Parquet por tabla.
Salidas   : ``datos/<versión>/`` con el manifiesto y los Parquet verificados por sha256, y
            ``datos/gold.duckdb`` con una tabla por Parquet más ``producto_gold``, una fila con la
            versión y la huella. Código de salida 1 si la huella, un archivo o el release no
            cuadran; en ese caso no deja archivos a medias.
Ejecución : ``.venv/Scripts/python -m herramientas.descargar_gold``; con todo ya verificado no
            descarga ni reescribe nada, así que es reejecutable.
"""

import argparse
import hashlib
import json
import logging
import sys
import tomllib
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

import duckdb
import httpx2

RAIZ = Path(__file__).resolve().parent.parent
RUTA_CONFIGURACION = RAIZ / "config" / "producto.toml"
CARPETA_DATOS = RAIZ / "datos"
NOMBRE_MANIFIESTO = "manifiesto.json"
NOMBRE_BASE = "gold.duckdb"
TABLA_PRODUCTO = "producto_gold"
URL_RELEASE = "https://github.com/{repositorio}/releases/download/{version}/{archivo}"
TIEMPO_LIMITE_SEGUNDOS = 60
CODIGO_NO_ENCONTRADO = 404
SUFIJO_TEMPORAL = ".parcial"

logger = logging.getLogger(__name__)


class Producto(NamedTuple):
    """Versión del producto que consume el agente, como la fija la configuración.

    Attributes:
        repositorio: repositorio de GitHub que publica el release, como ``dueno/nombre``.
        version: etiqueta del release, como ``gold-v1``.
        sha256_manifiesto: huella del ``manifiesto.json`` publicado.
    """

    repositorio: str
    version: str
    sha256_manifiesto: str


class DescargaInvalidaError(Exception):
    """El release no existe o lo descargado no coincide con la huella fijada."""


# Configuración y verificación


def leer_producto(ruta: Path) -> Producto:
    """Lee la versión fijada del producto.

    Args:
        ruta: archivo TOML con la tabla ``[producto]``.

    Returns:
        El producto.
    """
    with ruta.open("rb") as archivo:
        seccion = tomllib.load(archivo)["producto"]
    return Producto(seccion["repositorio"], seccion["version"], seccion["sha256_manifiesto"])


def calcular_sha256(contenido: bytes) -> str:
    """Calcula el sha256 de un contenido.

    Args:
        contenido: bytes del archivo.

    Returns:
        El hash en hexadecimal.
    """
    return hashlib.sha256(contenido).hexdigest()


def archivo_verificado(ruta: Path, sha256: str) -> bool:
    """Dice si un archivo local existe y tiene el sha256 esperado.

    Args:
        ruta: archivo local.
        sha256: hash esperado.

    Returns:
        True si existe y coincide.
    """
    return ruta.is_file() and calcular_sha256(ruta.read_bytes()) == sha256


def leer_manifiesto(contenido: bytes) -> dict[str, Any]:
    """Interpreta el manifiesto, con las cifras como decimales exactos.

    Args:
        contenido: bytes de ``manifiesto.json``.

    Returns:
        El manifiesto.
    """
    return json.loads(contenido.decode("utf-8"), parse_float=Decimal)


# Descarga


def descargar(cliente: httpx2.Client, producto: Producto, archivo: str) -> bytes:
    """Descarga un archivo del release.

    Args:
        cliente: cliente HTTP.
        producto: versión del producto.
        archivo: nombre del archivo adjunto al release.

    Returns:
        El contenido.

    Raises:
        DescargaInvalidaError: si el release o el archivo no existen, o el servidor falla.
    """
    url = URL_RELEASE.format(
        repositorio=producto.repositorio, version=producto.version, archivo=archivo
    )
    respuesta = cliente.get(url)
    if respuesta.status_code == CODIGO_NO_ENCONTRADO:
        raise DescargaInvalidaError(
            f"No se pudo descargar {archivo}: el release {producto.version} de "
            f"{producto.repositorio} no existe o no lo trae (código 404)"
        )
    if respuesta.is_error:
        raise DescargaInvalidaError(
            f"No se pudo descargar {archivo}: código {respuesta.status_code} en {url}"
        )
    return respuesta.content


def escribir_verificado(ruta: Path, contenido: bytes, sha256: str) -> None:
    """Escribe un archivo solo si su sha256 coincide, pasando por un temporal.

    Args:
        ruta: destino final.
        contenido: bytes descargados.
        sha256: hash esperado.

    Raises:
        DescargaInvalidaError: si el hash no coincide; el destino no se toca.
    """
    recibido = calcular_sha256(contenido)
    if recibido != sha256:
        raise DescargaInvalidaError(
            f"sha256 inválido en {ruta.name}: esperado {sha256}, recibido {recibido}"
        )
    temporal = ruta.with_name(ruta.name + SUFIJO_TEMPORAL)
    temporal.write_bytes(contenido)
    temporal.replace(ruta)


def obtener_manifiesto(
    cliente_fabrica: Callable[[], httpx2.Client], producto: Producto, carpeta: Path
) -> tuple[dict[str, Any], int]:
    """Usa el manifiesto local si ya tiene la huella; si no, lo descarga y lo verifica.

    Args:
        cliente_fabrica: crea el cliente HTTP cuando hace falta descargar.
        producto: versión del producto.
        carpeta: carpeta local de la versión.

    Returns:
        El manifiesto y la cantidad de archivos descargados (0 o 1).

    Raises:
        DescargaInvalidaError: si el manifiesto descargado no tiene la huella fijada.
    """
    ruta = carpeta / NOMBRE_MANIFIESTO
    if archivo_verificado(ruta, producto.sha256_manifiesto):
        return leer_manifiesto(ruta.read_bytes()), 0
    with cliente_fabrica() as cliente:
        contenido = descargar(cliente, producto, NOMBRE_MANIFIESTO)
    recibido = calcular_sha256(contenido)
    if recibido != producto.sha256_manifiesto:
        raise DescargaInvalidaError(
            f"Huella del manifiesto inválida para {producto.version}: fijada "
            f"{producto.sha256_manifiesto}, publicada {recibido}. Si el release cambió, se fija "
            "la huella nueva con un commit; si no, el release fue alterado"
        )
    manifiesto = leer_manifiesto(contenido)
    if manifiesto["version"] != producto.version:
        raise DescargaInvalidaError(
            f"Versión inválida en el manifiesto: {manifiesto['version']}, se esperaba "
            f"{producto.version}"
        )
    carpeta.mkdir(parents=True, exist_ok=True)
    escribir_verificado(ruta, contenido, producto.sha256_manifiesto)
    return manifiesto, 1


def obtener_tablas(
    cliente_fabrica: Callable[[], httpx2.Client],
    producto: Producto,
    manifiesto: dict[str, Any],
    carpeta: Path,
) -> int:
    """Descarga los Parquet que faltan o que no tienen el sha256 del manifiesto.

    Args:
        cliente_fabrica: crea el cliente HTTP cuando hace falta descargar.
        producto: versión del producto.
        manifiesto: manifiesto verificado.
        carpeta: carpeta local de la versión.

    Returns:
        La cantidad de archivos descargados.
    """
    pendientes = [
        tabla
        for tabla in manifiesto["tablas"]
        if not archivo_verificado(carpeta / tabla["archivo"], tabla["sha256"])
    ]
    if not pendientes:
        return 0
    with cliente_fabrica() as cliente:
        for tabla in pendientes:
            contenido = descargar(cliente, producto, tabla["archivo"])
            escribir_verificado(carpeta / tabla["archivo"], contenido, tabla["sha256"])
            logger.info("Descargado %s, %d filas", tabla["archivo"], tabla["filas"])
    return len(pendientes)


# Base local


def base_al_dia(ruta: Path, producto: Producto) -> bool:
    """Dice si la base DuckDB ya se armó con esta versión y esta huella.

    Args:
        ruta: archivo ``gold.duckdb``.
        producto: versión del producto.

    Returns:
        True si la base existe y su ``producto_gold`` coincide.
    """
    if not ruta.is_file():
        return False
    with duckdb.connect(str(ruta), read_only=True) as conexion:
        existe = conexion.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?;",
            [TABLA_PRODUCTO],
        ).fetchone()[0]
        if not existe:
            return False
        fila = conexion.execute(
            f"SELECT version, sha256_manifiesto FROM {TABLA_PRODUCTO};"  # noqa: S608
        ).fetchone()
    return fila == (producto.version, producto.sha256_manifiesto)


def armar_base(ruta: Path, producto: Producto, manifiesto: dict[str, Any], carpeta: Path) -> None:
    """Arma la base DuckDB desde los Parquet verificados y la reemplaza entera.

    Args:
        ruta: archivo ``gold.duckdb`` final.
        producto: versión del producto.
        manifiesto: manifiesto verificado.
        carpeta: carpeta local de la versión, con los Parquet.
    """
    temporal = ruta.with_name(ruta.name + SUFIJO_TEMPORAL)
    temporal.unlink(missing_ok=True)
    with duckdb.connect(str(temporal)) as conexion:
        for tabla in manifiesto["tablas"]:
            # El nombre sale del manifiesto verificado por su huella, no de una entrada.
            conexion.execute(
                f'CREATE TABLE "{tabla["nombre"]}" AS SELECT * FROM read_parquet(?);',  # noqa: S608
                [str(carpeta / tabla["archivo"])],
            )
        conexion.execute(
            f"CREATE TABLE {TABLA_PRODUCTO} AS SELECT ? AS version, ? AS sha256_manifiesto;",
            [producto.version, producto.sha256_manifiesto],
        )
    temporal.replace(ruta)


def sincronizar(
    producto: Producto,
    carpeta_datos: Path,
    cliente_fabrica: Callable[[], httpx2.Client],
) -> int:
    """Deja el producto verificado en disco y la base DuckDB al día, descargando solo lo que falta.

    Args:
        producto: versión del producto.
        carpeta_datos: carpeta ``datos`` del repo.
        cliente_fabrica: crea el cliente HTTP cuando hace falta descargar.

    Returns:
        La cantidad de archivos descargados; 0 si todo ya estaba verificado.

    Raises:
        DescargaInvalidaError: si el release, la huella o un archivo no cuadran.
    """
    carpeta = carpeta_datos / producto.version
    manifiesto, descargados = obtener_manifiesto(cliente_fabrica, producto, carpeta)
    descargados += obtener_tablas(cliente_fabrica, producto, manifiesto, carpeta)
    ruta_base = carpeta_datos / NOMBRE_BASE
    if descargados or not base_al_dia(ruta_base, producto):
        armar_base(ruta_base, producto, manifiesto, carpeta)
        logger.info("Armada %s con %d tablas", ruta_base.name, len(manifiesto["tablas"]))
    return descargados


def crear_cliente() -> httpx2.Client:
    """Crea el cliente HTTP de la descarga; GitHub redirige cada archivo a su almacenamiento.

    Returns:
        El cliente.
    """
    return httpx2.Client(follow_redirects=True, timeout=TIEMPO_LIMITE_SEGUNDOS)


def main(argumentos: list[str] | None = None) -> int:
    """Lee la configuración y sincroniza el producto.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si el producto quedó verificado; 1 si no.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--configuracion", type=Path, default=RUTA_CONFIGURACION)
    parser.add_argument("--datos", type=Path, default=CARPETA_DATOS)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx2 registra cada pedido con la URL firmada a la que redirige GitHub: no aporta al log.
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    producto = leer_producto(opciones.configuracion)
    try:
        descargados = sincronizar(producto, opciones.datos, crear_cliente)
    except DescargaInvalidaError as error:
        logger.error("No se pudo verificar %s: %s", producto.version, error)
        return 1
    if descargados:
        logger.info("Descargados %d archivos de %s", descargados, producto.version)
    else:
        logger.info("Producto %s al día: no se descargó nada", producto.version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
