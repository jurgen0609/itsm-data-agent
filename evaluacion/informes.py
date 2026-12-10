"""Lee los informes de evaluación versionados y elige las corridas vigentes.

Entradas  : los informes ``evaluacion-*.json`` de ``docs/qa/``, que deja ``evaluacion.correr``.
Salidas   : los informes leídos, con su ruta, y las corridas completas de lo actual en orden de
            fecha. Lo usan el gate (capa ``evaluacion``) y el generador de la vitrina, para que
            «la última corrida» sea la misma en los dos.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agente.configuracion import RAIZ

CARPETA_QA = RAIZ / "docs" / "qa"
PATRON_INFORMES = "evaluacion-*.json"
CORRIDAS_EXIGIDAS = 3


@dataclass(frozen=True)
class InformeVersionado:
    """Un informe de evaluación y el archivo que lo guarda.

    Attributes:
        ruta: archivo del informe.
        contenido: el informe tal como lo escribió ``evaluacion.correr``.
    """

    ruta: Path
    contenido: Mapping[str, Any]


def leer_informes(carpeta: Path = CARPETA_QA) -> list[InformeVersionado]:
    """Lee los informes de evaluación de una carpeta.

    Args:
        carpeta: carpeta de los informes.

    Returns:
        Los informes, en el orden de su nombre de archivo.
    """
    return [
        InformeVersionado(ruta, json.loads(ruta.read_text(encoding="utf-8")))
        for ruta in sorted(carpeta.glob(PATRON_INFORMES))
    ]


def elegir_vigentes(
    informes: Sequence[Mapping[str, Any]],
    actual: Mapping[str, str],
    cantidad: int = CORRIDAS_EXIGIDAS,
) -> list[Mapping[str, Any]]:
    """Elige las últimas corridas completas del modelo, el esfuerzo, el set y el prompt actuales.

    Args:
        informes: contenido de los informes.
        actual: modelo, esfuerzo, huella del set y del prompt vigentes.
        cantidad: corridas a devolver, como máximo.

    Returns:
        Las corridas, de la más antigua a la más reciente; la última es «la última corrida».
    """
    vigentes = sorted(
        (
            informe
            for informe in informes
            if not informe["parcial"]
            and all(informe[clave] == valor for clave, valor in actual.items())
        ),
        key=lambda informe: informe["fecha"],
    )
    return vigentes[-cantidad:]
