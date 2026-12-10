"""Graba para la regresión las corridas en vivo que tienen su informe en ``docs/qa/``.

Entradas  : ``docs/qa/evaluacion-*.json`` (qué corridas) y ``datos/ctrl.duckdb`` (sus respuestas
            y consultas).
Salidas   : ``evaluacion/grabaciones/<corrida>.json``, una por corrida del prompt y set vigentes;
            borra las grabaciones de otras corridas.
Ejecución : ``.venv/Scripts/python -m herramientas.grabar_regresion``; reejecutable, con las mismas
            corridas deja los mismos archivos.
"""

import json
import logging
import sys
from pathlib import Path
from typing import Any

import duckdb

from agente.configuracion import RAIZ
from agente.ctrl import RUTA_CTRL
from evaluacion.regresion import CARPETA_GRABACIONES, leer_turnos

CARPETA_QA = RAIZ / "docs" / "qa"
PATRON_INFORMES = "evaluacion-*.json"
CORRIDAS_DE_LA_RACHA = 3
CAMPOS_CABECERA = ("corrida", "fecha", "modelo", "esfuerzo", "huella_set", "huella_prompt")
BLOQUE_PENSAMIENTO = "thinking"

logger = logging.getLogger(__name__)


def leer_corridas(conexion: duckdb.DuckDBPyConnection) -> set[str]:
    """Lista las corridas que la base ``ctrl`` tiene registradas.

    Args:
        conexion: conexión a la base ``ctrl``.

    Returns:
        Sus identificadores.
    """
    return {fila[0] for fila in conexion.execute("SELECT IdCorrida FROM corrida").fetchall()}


def leer_racha(registradas: set[str], carpeta: Path = CARPETA_QA) -> list[dict[str, Any]]:
    """Lee los informes de las últimas corridas grabables con el prompt y el set más recientes.

    Una corrida lanzada en GitHub deja su informe, pero su registro no está en el ``ctrl`` local.

    Args:
        registradas: corridas que tiene la base ``ctrl``.
        carpeta: carpeta con los informes versionados.

    Returns:
        Hasta 3 informes, del más antiguo al más reciente.
    """
    informes = sorted(
        (json.loads(ruta.read_text(encoding="utf-8")) for ruta in carpeta.glob(PATRON_INFORMES)),
        key=lambda informe: informe["fecha"],
    )
    if not informes:
        return []
    huellas = ("huella_set", "huella_prompt")
    vigentes = [
        informe
        for informe in informes
        if informe["corrida"] in registradas
        and all(informe[h] == informes[-1][h] for h in huellas)
    ]
    return vigentes[-CORRIDAS_DE_LA_RACHA:]


def quitar_firmas(respuesta: dict[str, Any]) -> dict[str, Any]:
    """Vacía la firma de cada bloque de pensamiento de una respuesta de la API.

    Una grabación no vuelve a la API: la firma solo pesa y un escáner la toma por un secreto.

    Args:
        respuesta: mensaje de la API en JSON.

    Returns:
        El mismo mensaje, sin firmas.
    """
    contenido = [
        {**bloque, "signature": ""} if bloque["type"] == BLOQUE_PENSAMIENTO else bloque
        for bloque in respuesta["content"]
    ]
    return {**respuesta, "content": contenido}


def armar_grabacion(
    conexion: duckdb.DuckDBPyConnection, informe: dict[str, Any]
) -> dict[str, Any]:
    """Arma la grabación de una corrida.

    Args:
        conexion: conexión a la base ``ctrl``.
        informe: informe de la corrida.

    Returns:
        La cabecera del informe y, por pregunta, sus turnos.
    """
    preguntas = leer_turnos(conexion, informe["corrida"])
    for turnos in preguntas.values():
        for turno in turnos:
            turno["llamadas"] = [quitar_firmas(llamada) for llamada in turno["llamadas"]]
    cabecera = {campo: informe[campo] for campo in CAMPOS_CABECERA}
    return {**cabecera, "preguntas": preguntas}


def escribir_grabaciones(grabaciones: list[dict[str, Any]], carpeta: Path) -> None:
    """Escribe las grabaciones y borra las que ya no son de la racha.

    Args:
        grabaciones: grabaciones armadas.
        carpeta: carpeta destino.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    nombres = set()
    for grabacion in grabaciones:
        ruta = carpeta / f"{grabacion['corrida'][:8]}.json"
        texto = json.dumps(grabacion, ensure_ascii=False, indent=1)
        ruta.write_text(f"{texto}\n", encoding="utf-8", newline="\n")
        nombres.add(ruta.name)
    for sobrante in carpeta.glob("*.json"):
        if sobrante.name not in nombres:
            sobrante.unlink()


def main() -> int:
    """Graba la racha vigente.

    Returns:
        0 si se grabó; 1 si faltan informes o registros.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with duckdb.connect(str(RUTA_CTRL), read_only=True) as conexion:
        informes = leer_racha(leer_corridas(conexion))
        if len(informes) < CORRIDAS_DE_LA_RACHA:
            logger.error(
                "No se pudo grabar: hay %d informes vigentes con registro en ctrl y se "
                "necesitan %d",
                len(informes),
                CORRIDAS_DE_LA_RACHA,
            )
            return 1
        grabaciones = [armar_grabacion(conexion, informe) for informe in informes]
    escribir_grabaciones(grabaciones, CARPETA_GRABACIONES)
    logger.info("Grabadas %d corridas en %s", len(grabaciones), CARPETA_GRABACIONES.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
