"""Escribe en ``pruebas/sql_compilado/`` el SQL del compilador para cada consulta de referencia.

Entradas  : el catálogo de ``semantica/``, ``evaluacion/referencia/consultas.yaml`` y los miembros
            de ``datos/gold.duckdb``.
Salidas   : un archivo por consulta y ``cifras_del_dato.sql``; las pruebas comparan el compilador
            contra ellos.
Ejecución : ``.venv/Scripts/python -m herramientas.generar_sql_compilado``; reejecutable.
"""

import logging
import sys
from pathlib import Path

import duckdb
import yaml

from herramientas.descargar_gold import CARPETA_DATOS, NOMBRE_BASE
from semantica.catalogo import Catalogo, cargar_catalogo, cargar_miembros
from semantica.compilador import Consulta, SqlCompilado, compilar, compilar_cifras

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_REFERENCIA = RAIZ / "evaluacion" / "referencia"
RUTA_CONSULTAS = CARPETA_REFERENCIA / "consultas.yaml"
CARPETA_COMPILADO = RAIZ / "pruebas" / "sql_compilado"
NOMBRE_CIFRAS = "cifras_del_dato"
EJECUCION = ".venv/Scripts/python -m herramientas.generar_sql_compilado"

logger = logging.getLogger(__name__)


def cargar_consultas(ruta: Path = RUTA_CONSULTAS) -> dict[str, Consulta]:
    """Lee las consultas de referencia.

    Args:
        ruta: archivo ``consultas.yaml``.

    Returns:
        La consulta de cada nombre de archivo.
    """
    consultas = {}
    for nombre, campos in yaml.safe_load(ruta.read_text(encoding="utf-8")).items():
        campos["agrupacion"] = tuple(campos.get("agrupacion", ()))
        campos["filtros"] = {
            dimension: tuple(valores) for dimension, valores in campos.get("filtros", {}).items()
        }
        consultas[nombre] = Consulta(**campos)
    return consultas


def texto_archivo(nombre: str, compilado: SqlCompilado) -> str:
    """Antepone la cabecera al SQL compilado, como queda guardado.

    Args:
        nombre: nombre del archivo sin extensión.
        compilado: resultado del compilador.

    Returns:
        El contenido del archivo.
    """
    parametros = ", ".join(
        f"${numero} = {valor}" for numero, valor in enumerate(compilado.parametros, 1)
    )
    return (
        f"-- Propósito : guarda el SQL que el compilador emite para {nombre}.\n"
        f"-- Entradas  : el producto gold; parámetros: {parametros or 'ninguno'}.\n"
        "-- Salidas   : las filas de la consulta; solo lectura.\n"
        f"-- Ejecución : archivo generado con {EJECUCION}.\n"
        "\n"
        f"{compilado.sql}\n"
    )


def compilar_referencias(
    catalogo: Catalogo, miembros: dict[str, tuple[str, ...]]
) -> dict[str, str]:
    """Compila todas las consultas de referencia y las cifras del dato.

    Args:
        catalogo: catálogo validado.
        miembros: miembros válidos por dimensión.

    Returns:
        El contenido de cada archivo por su nombre sin extensión.
    """
    compilados = {
        nombre: compilar(catalogo, miembros, consulta)
        for nombre, consulta in cargar_consultas().items()
    }
    compilados[NOMBRE_CIFRAS] = compilar_cifras(catalogo)
    return {nombre: texto_archivo(nombre, sql) for nombre, sql in compilados.items()}


def main() -> int:
    """Genera los archivos de SQL compilado.

    Returns:
        0 si se escribieron.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    catalogo = cargar_catalogo()
    with duckdb.connect(str(CARPETA_DATOS / NOMBRE_BASE), read_only=True) as conexion:
        miembros = cargar_miembros(conexion, catalogo)
    textos = compilar_referencias(catalogo, miembros)
    CARPETA_COMPILADO.mkdir(parents=True, exist_ok=True)
    for nombre, texto in textos.items():
        (CARPETA_COMPILADO / f"{nombre}.sql").write_text(texto, encoding="utf-8", newline="\n")
    logger.info("Escritos %d archivos en %s", len(textos), CARPETA_COMPILADO.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
