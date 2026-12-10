"""Calcula el costo en dólares de una llamada a la API desde su ``usage`` y el precio fechado.

Entradas  : el ``usage`` de una respuesta de la API y el ``Precio`` de ``config/precios.toml``.
Salidas   : el costo de la llamada, con la tarifa corta o la larga según el tamaño del prompt.

El prompt cuenta completo para elegir la tarifa: la entrada sin caché, la que se escribe en caché
y la que se lee de ella.
"""

from dataclasses import dataclass
from typing import Any

from agente.configuracion import Precio

TOKENS_POR_MILLON = 1_000_000


@dataclass(frozen=True)
class Tokens:
    """Los tokens de una llamada, como los informa la API.

    Attributes:
        entrada: entrada que no pasó por la caché.
        salida: salida, con el pensamiento incluido.
        escritura_cache: entrada que se escribió en caché.
        lectura_cache: entrada que se leyó de caché.
    """

    entrada: int
    salida: int
    escritura_cache: int
    lectura_cache: int

    @property
    def prompt(self) -> int:
        """Tamaño del prompt completo, el que decide la tarifa."""
        return self.entrada + self.escritura_cache + self.lectura_cache


def leer_tokens(usage: Any) -> Tokens:
    """Lee los tokens de un ``usage`` de la API; un campo ausente o nulo cuenta 0.

    Args:
        usage: el ``usage`` de la respuesta.

    Returns:
        Los tokens de la llamada.
    """
    return Tokens(
        entrada=getattr(usage, "input_tokens", 0) or 0,
        salida=getattr(usage, "output_tokens", 0) or 0,
        escritura_cache=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        lectura_cache=getattr(usage, "cache_read_input_tokens", 0) or 0,
    )


def calcular_costo(tokens: Tokens, precio: Precio) -> float:
    """Calcula el costo de una llamada.

    Args:
        tokens: los tokens de la llamada.
        precio: el precio del modelo.

    Returns:
        El costo en dólares.
    """
    larga = tokens.prompt > precio.umbral_tarifa_larga_tokens
    entrada = precio.entrada_larga_usd_por_millon if larga else precio.entrada_usd_por_millon
    salida = precio.salida_larga_usd_por_millon if larga else precio.salida_usd_por_millon
    total = (
        tokens.entrada * entrada
        + tokens.escritura_cache * entrada * precio.factor_escritura_cache
        + tokens.lectura_cache * entrada * precio.factor_lectura_cache
        + tokens.salida * salida
    )
    return total / TOKENS_POR_MILLON
