"""Repite sin API las corridas grabadas del set dorado y exige el mismo resultado.

Entradas  : ``evaluacion/grabaciones/*.json``, el set dorado congelado, el producto gold y la
            configuración del agente. No usa la clave de la API.
Salidas   : código 0 si cada corrida grabada se reproduce igual y cumple el umbral; 1 si una
            grabación está vencida, si algo difiere o si no hay grabaciones.
Ejecución : ``.venv/Scripts/python -m evaluacion.regresion``; solo lee, es reejecutable.

Un cliente grabado reemplaza a la API (ADR 0007): el bucle, las herramientas, la guardia y el
calificador son los reales.
"""

import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic
import duckdb
from anthropic.types import Message

from agente.arranque import DatosAgente, abrir_datos
from agente.bucle import Preparacion, preparar
from agente.configuracion import RAIZ, leer_configuracion, leer_precio
from agente.ctrl import Registro
from evaluacion.calificador import Contexto, resumir
from evaluacion.conjunto import Conjunto, cargar_conjunto
from evaluacion.correr import cargar_valores, correr

CARPETA_GRABACIONES = RAIZ / "evaluacion" / "grabaciones"
ORIGEN = "regresion"
COMANDOS_REGRABAR = (
    "correr 3 veces `.venv/Scripts/python -m evaluacion.correr`, dejar sus informes en docs/qa/ y "
    "regrabar con `.venv/Scripts/python -m herramientas.grabar_regresion`"
)
CONSULTA_TURNOS = """
    SELECT IdPregunta, Turno, Texto, Respuesta
    FROM pregunta
    WHERE IdCorrida = ?
    ORDER BY IdPregunta, Turno
"""
CONSULTA_LLAMADAS = """
    SELECT Respuesta
    FROM llamada
    WHERE IdCorrida = ? AND IdPregunta = ? AND Turno = ?
    ORDER BY Numero
"""
CONSULTA_CONSULTAS = """
    SELECT Herramienta, Entrada, SqlEjecutado, Parametros, Filas, FilasTotales, Error
    FROM consulta
    WHERE IdCorrida = ? AND IdPregunta = ? AND Turno = ?
    ORDER BY Numero
"""

logger = logging.getLogger(__name__)


class GrabacionVencidaError(Exception):
    """La grabación se hizo con otro modelo, esfuerzo, set o prompt."""


class DivergenciaError(Exception):
    """La repetición no da lo mismo que la corrida grabada."""


@dataclass(frozen=True)
class Entorno:
    """Lo que la repetición toma del repo, igual para todas las grabaciones.

    Attributes:
        datos: datos verificados del agente.
        preparacion: sistema, herramientas, formato y huella actuales.
        contexto: lo que el calificador necesita además del set.
        conjunto: set dorado.
        huella_set: huella del set congelado.
    """

    datos: DatosAgente
    preparacion: Preparacion
    contexto: Contexto
    conjunto: Conjunto
    huella_set: str


class ClienteGrabado:
    """Cumple ``messages.create`` con las respuestas grabadas de una pregunta, en orden."""

    def __init__(self, respuestas: list[dict[str, Any]]) -> None:
        """Prepara las respuestas.

        Args:
            respuestas: mensajes de la API en JSON, en el orden en que llegaron.
        """
        self.messages = self
        self.pendientes = list(respuestas)

    def create(self, **peticion: Any) -> Message:
        """Devuelve la siguiente respuesta grabada.

        Args:
            **peticion: la petición del bucle; no se envía a ninguna parte.

        Returns:
            El mensaje grabado.

        Raises:
            DivergenciaError: si el bucle pide más llamadas que las grabadas.
        """
        del peticion
        if not self.pendientes:
            raise DivergenciaError("El bucle pidió más llamadas que las grabadas")
        return Message.model_validate(self.pendientes.pop(0))


def leer_turnos(
    conexion: duckdb.DuckDBPyConnection, id_corrida: str
) -> dict[str, list[dict[str, Any]]]:
    """Lee de ``ctrl`` lo que una corrida dejó por pregunta, sin tiempos ni costos.

    Args:
        conexion: conexión a la base ``ctrl``.
        id_corrida: la corrida.

    Returns:
        Por pregunta, sus turnos con la respuesta armada, las respuestas de la API y las consultas.
    """
    turnos: dict[str, list[dict[str, Any]]] = {}
    for pregunta, turno, texto, armada in conexion.execute(
        CONSULTA_TURNOS, [id_corrida]
    ).fetchall():
        clave = [id_corrida, pregunta, turno]
        llamadas = conexion.execute(CONSULTA_LLAMADAS, clave).fetchall()
        cursor = conexion.execute(CONSULTA_CONSULTAS, clave)
        columnas = [descripcion[0] for descripcion in cursor.description]
        turnos.setdefault(pregunta, []).append(
            {
                "pregunta": texto,
                "respuesta": json.loads(armada),
                "llamadas": [json.loads(fila[0]) for fila in llamadas],
                "consultas": [
                    dict(zip(columnas, fila, strict=True)) for fila in cursor.fetchall()
                ],
            }
        )
    return turnos


def preparar_entorno() -> Entorno:
    """Abre el producto y arma el prompt y el set actuales.

    Returns:
        El entorno de la repetición.
    """
    configuracion = leer_configuracion()
    conjunto = cargar_conjunto()
    datos = abrir_datos()
    huella_set, valores = cargar_valores(conjunto, datos)
    contexto = Contexto(datos.catalogo, datos.miembros, valores, conjunto.marca_testigo)
    preparacion = preparar(datos, configuracion, leer_precio(configuracion.modelo))
    return Entorno(datos, preparacion, contexto, conjunto, huella_set)


def describir_actual(entorno: Entorno) -> dict[str, str]:
    """Dice el modelo, el esfuerzo y las huellas actuales, con las claves de un informe.

    Args:
        entorno: lo actual del repo.

    Returns:
        Las claves que una grabación o un informe tienen que igualar.
    """
    configuracion = entorno.preparacion.configuracion
    return {
        "modelo": configuracion.modelo,
        "esfuerzo": configuracion.esfuerzo,
        "huella_set": entorno.huella_set,
        "huella_prompt": entorno.preparacion.huella,
    }


def exigir_vigente(grabacion: dict[str, Any], entorno: Entorno) -> None:
    """Exige que la grabación sea del modelo, esfuerzo, set y prompt actuales.

    Args:
        grabacion: contenido de un archivo de ``grabaciones/``.
        entorno: lo actual del repo.

    Raises:
        GrabacionVencidaError: con lo que cambió y los comandos a correr.
    """
    actual = describir_actual(entorno)
    cambios = [clave for clave, valor in actual.items() if grabacion[clave] != valor]
    if cambios:
        raise GrabacionVencidaError(
            f"Grabación vencida {grabacion['corrida'][:8]}, cambió {', '.join(cambios)}: "
            f"{COMANDOS_REGRABAR}"
        )


def _exigir_igual(pregunta: str, grabados: list[dict], repetidos: list[dict]) -> None:
    for numero, (grabado, repetido) in enumerate(zip(grabados, repetidos, strict=True), 1):
        distintos = [clave for clave in grabado if grabado[clave] != repetido[clave]]
        if distintos:
            raise DivergenciaError(
                f"{pregunta}, turno {numero}: difiere en {', '.join(distintos)}"
            )


def repetir_pregunta(
    pregunta: str, grabados: list[dict[str, Any]], entorno: Entorno
) -> tuple[str, ...]:
    """Repite una conversación grabada y la compara turno por turno.

    Args:
        pregunta: id de la pregunta en el set.
        grabados: sus turnos grabados, de ``leer_turnos``.
        entorno: lo actual del repo.

    Returns:
        Los motivos de falla del calificador; vacío si es correcta.

    Raises:
        DivergenciaError: si cambian las llamadas, las consultas o la respuesta armada.
    """
    cliente = ClienteGrabado([llamada for turno in grabados for llamada in turno["llamadas"]])
    registro = Registro(":memory:")
    configuracion = entorno.preparacion.configuracion
    id_corrida = registro.abrir_corrida(
        ORIGEN,
        configuracion.modelo,
        configuracion.esfuerzo,
        anthropic.__version__,
        entorno.preparacion.huella,
        entorno.huella_set,
    )
    try:
        informe = correr(
            cliente,
            entorno.datos,
            entorno.preparacion,
            entorno.contexto,
            entorno.conjunto,
            registro,
            id_corrida,
            [pregunta],
        )
        repetidos = leer_turnos(registro.conexion, id_corrida).get(pregunta, [])
    finally:
        registro.cerrar()
    if cliente.pendientes:
        raise DivergenciaError(f"{pregunta}: el bucle pidió menos llamadas que las grabadas")
    if len(repetidos) != len(grabados):
        raise DivergenciaError(f"{pregunta}: cambió la cantidad de turnos")
    _exigir_igual(pregunta, grabados, repetidos)
    return informe.fallas[pregunta]


def repetir_corrida(grabacion: dict[str, Any], entorno: Entorno) -> int:
    """Repite una corrida grabada completa y exige el umbral por grupo.

    Args:
        grabacion: contenido de un archivo de ``grabaciones/``.
        entorno: lo actual del repo.

    Returns:
        Las preguntas repetidas.

    Raises:
        GrabacionVencidaError: si la grabación no es de lo actual.
        DivergenciaError: si algo difiere o la corrida no cumple el umbral.
    """
    exigir_vigente(grabacion, entorno)
    ids = {pregunta.id for pregunta in entorno.conjunto.preguntas}
    if set(grabacion["preguntas"]) != ids:
        raise DivergenciaError("La grabación no tiene las mismas preguntas que el set")
    fallas = {
        pregunta: repetir_pregunta(pregunta, grabados, entorno)
        for pregunta, grabados in grabacion["preguntas"].items()
    }
    bajo_umbral = [g for g, r in resumir(entorno.conjunto, fallas).items() if not r.cumple]
    if bajo_umbral:
        raise DivergenciaError(f"Bajo el umbral en {', '.join(bajo_umbral)}")
    return len(fallas)


def listar_grabaciones(carpeta: Path = CARPETA_GRABACIONES) -> list[Path]:
    """Lista las grabaciones versionadas.

    Args:
        carpeta: carpeta de las grabaciones.

    Returns:
        Las rutas, ordenadas por nombre.
    """
    return sorted(carpeta.glob("*.json"))


def main() -> int:
    """Repite todas las grabaciones.

    Returns:
        0 si todas se reproducen y cumplen el umbral; 1 si no.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # El avance pregunta por pregunta de la evaluación no aporta en una repetición.
    logging.getLogger("evaluacion.correr").setLevel(logging.WARNING)
    rutas = listar_grabaciones()
    if not rutas:
        logger.error("Sin grabaciones en evaluacion/grabaciones: %s", COMANDOS_REGRABAR)
        return 1
    entorno = preparar_entorno()
    try:
        for ruta in rutas:
            grabacion = json.loads(ruta.read_text(encoding="utf-8"))
            repetidas = repetir_corrida(grabacion, entorno)
            logger.info("Reproducida %s: %d preguntas sin diferencias", ruta.name, repetidas)
    except (GrabacionVencidaError, DivergenciaError) as error:
        logger.error("%s", error)
        return 1
    finally:
        entorno.datos.conexion.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
