"""Congela el set dorado: escribe sus valores esperados y su huella.

Entradas  : ``evaluacion/preguntas.yaml``, los SQL de referencia que cita, ``datos/gold.duckdb`` y
            la huella del producto en ``config/producto.toml``.
Salidas   : ``evaluacion/set_congelado.json``, con la huella y las filas de cada referencia.
Ejecución : ``.venv/Scripts/python -m herramientas.congelar_set``; reejecutable. Cambiar el set
            congelado es un commit con motivo.
"""

import json
import logging
import sys
from decimal import Decimal
from typing import Any

import duckdb

from evaluacion.conjunto import (
    RUTA_CONGELADO,
    Conjunto,
    calcular_huella,
    cargar_conjunto,
    referencias,
    ruta_referencia,
)
from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    RUTA_CONFIGURACION,
    Producto,
    leer_producto,
)

# La suma en paralelo de DuckDB puede variar en los últimos bits entre corridas.
DECIMALES_GUARDADOS = 6

logger = logging.getLogger(__name__)


def _normalizar(valor: Any) -> Any:
    if not isinstance(valor, (float, Decimal)):
        return valor
    redondeado = round(float(valor), DECIMALES_GUARDADOS)
    return int(redondeado) if redondeado.is_integer() else redondeado


def leer_valores(
    conexion: duckdb.DuckDBPyConnection, conjunto: Conjunto
) -> dict[str, list[dict[str, Any]]]:
    """Corre los SQL de referencia que el set cita.

    Args:
        conexion: conexión de solo lectura al producto gold.
        conjunto: set dorado.

    Returns:
        Las filas de cada referencia, ordenadas para que el archivo no cambie entre corridas.
    """
    valores = {}
    for nombre in referencias(conjunto):
        cursor = conexion.execute(ruta_referencia(nombre).read_text(encoding="utf-8"))
        columnas = [descripcion[0] for descripcion in cursor.description]
        filas = [
            dict(zip(columnas, map(_normalizar, fila), strict=True)) for fila in cursor.fetchall()
        ]
        valores[nombre] = sorted(filas, key=lambda fila: [str(valor) for valor in fila.values()])
    return valores


def armar_congelado(
    conexion: duckdb.DuckDBPyConnection, conjunto: Conjunto, producto: Producto
) -> dict[str, Any]:
    """Reúne la huella del set y sus valores esperados.

    Args:
        conexion: conexión de solo lectura al producto gold.
        conjunto: set dorado.
        producto: producto de datos fijado en la configuración.

    Returns:
        El contenido de ``set_congelado.json``.
    """
    return {
        "huella": calcular_huella(conjunto, producto.sha256_manifiesto),
        "producto": producto.version,
        "valores": leer_valores(conexion, conjunto),
    }


def main() -> int:
    """Escribe el set congelado.

    Returns:
        0 si se escribió.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conjunto = cargar_conjunto()
    producto = leer_producto(RUTA_CONFIGURACION)
    with duckdb.connect(str(CARPETA_DATOS / NOMBRE_BASE), read_only=True) as conexion:
        congelado = armar_congelado(conexion, conjunto, producto)
    texto = json.dumps(congelado, ensure_ascii=False, indent=2)
    RUTA_CONGELADO.write_text(f"{texto}\n", encoding="utf-8", newline="\n")
    logger.info(
        "Congeladas %d preguntas y %d referencias con huella %s",
        len(conjunto.preguntas),
        len(congelado["valores"]),
        congelado["huella"][:12],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
