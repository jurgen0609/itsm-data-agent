"""Lee el modelo, el esfuerzo, los topes y los precios del agente, y la clave de la API.

Entradas  : ``config/agente.toml``, ``config/precios.toml`` y el ``.env`` de la raíz, del que sale
            ``ANTHROPIC_API_KEY``; la clave nunca se imprime ni se registra.
Salidas   : la ``Configuracion`` y el ``Precio`` del modelo; ``ConfiguracionInvalidaError`` si
            falta la clave o el modelo no tiene precio.
"""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
RUTA_AGENTE = RAIZ / "config" / "agente.toml"
RUTA_PRECIOS = RAIZ / "config" / "precios.toml"
RUTA_ENTORNO = RAIZ / ".env"
VARIABLE_CLAVE = "ANTHROPIC_API_KEY"


class ConfiguracionInvalidaError(Exception):
    """Falta la clave de la API o el modelo configurado no tiene precio."""


@dataclass(frozen=True)
class Topes:
    """Límites que el código impone a cada pregunta y a cada corrida (spec, sección 8)."""

    llamadas_por_pregunta: int
    max_tokens: int
    costo_por_pregunta_usd: float
    costo_por_corrida_usd: float
    filas_por_consulta: int


@dataclass(frozen=True)
class Configuracion:
    """Modelo, esfuerzo y topes del agente."""

    modelo: str
    esfuerzo: str
    topes: Topes


@dataclass(frozen=True)
class Precio:
    """Precio de un modelo por millón de tokens, con su fecha.

    Attributes:
        fecha: día en que se verificó el precio, en ISO.
        umbral_tarifa_larga_tokens: tamaño de prompt desde el que rige la tarifa larga.
        entrada_usd_por_millon: entrada con la tarifa corta.
        salida_usd_por_millon: salida con la tarifa corta.
        entrada_larga_usd_por_millon: entrada con la tarifa larga.
        salida_larga_usd_por_millon: salida con la tarifa larga.
        factor_escritura_cache: múltiplo de la entrada que cuesta escribir en caché.
        factor_lectura_cache: múltiplo de la entrada que cuesta leer de caché.
    """

    fecha: str
    umbral_tarifa_larga_tokens: int
    entrada_usd_por_millon: float
    salida_usd_por_millon: float
    entrada_larga_usd_por_millon: float
    salida_larga_usd_por_millon: float
    factor_escritura_cache: float
    factor_lectura_cache: float


def leer_configuracion(ruta: Path = RUTA_AGENTE) -> Configuracion:
    """Lee el modelo, el esfuerzo y los topes.

    Args:
        ruta: archivo TOML con las tablas ``[modelo]`` y ``[topes]``.

    Returns:
        La configuración.
    """
    with ruta.open("rb") as archivo:
        declarado = tomllib.load(archivo)
    modelo = declarado["modelo"]
    return Configuracion(modelo["id"], modelo["esfuerzo"], Topes(**declarado["topes"]))


def leer_precio(modelo: str, ruta: Path = RUTA_PRECIOS) -> Precio:
    """Lee el precio de un modelo.

    Args:
        modelo: identificador del modelo, como en ``config/agente.toml``.
        ruta: archivo TOML de precios.

    Returns:
        El precio del modelo.

    Raises:
        ConfiguracionInvalidaError: si el modelo no tiene precio declarado.
    """
    with ruta.open("rb") as archivo:
        declarado = tomllib.load(archivo)
    if modelo not in declarado["modelos"]:
        raise ConfiguracionInvalidaError(f"Modelo sin precio en {ruta.name}: {modelo}")
    return Precio(str(declarado["fecha"]), **declarado["modelos"][modelo])


def cargar_clave(ruta: Path = RUTA_ENTORNO) -> None:
    """Deja ``ANTHROPIC_API_KEY`` en el entorno, desde el ``.env`` si no estaba.

    Args:
        ruta: archivo ``.env``; una variable ya definida en el entorno no se pisa.

    Raises:
        ConfiguracionInvalidaError: si la clave no está ni en el entorno ni en el archivo.
    """
    load_dotenv(ruta, override=False)
    if not os.environ.get(VARIABLE_CLAVE):
        raise ConfiguracionInvalidaError(f"Falta {VARIABLE_CLAVE} en el entorno o en {ruta.name}")
