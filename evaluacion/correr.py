"""Corre el set dorado contra el agente, lo califica y deja la corrida en ``ctrl`` y en un informe.

Entradas  : ``evaluacion/preguntas.yaml`` y ``evaluacion/set_congelado.json`` (los valores
            esperados, con su huella), el producto gold, la configuración del agente y la clave
            de la API en ``.env``.
Salidas   : la corrida, cada turno, cada llamada y cada consulta en ``datos/ctrl.duckdb``; el
            informe en ``datos/informes/<corrida>.json``, con modelo, esfuerzo, fecha, resultado
            por grupo y costo.
Ejecución : ``.venv/Scripts/python -m evaluacion.correr`` (el set completo) o con
            ``--preguntas C01,N03`` o ``--limite 6`` (un subconjunto). Gasta API: el tope por
            corrida está en ``config/agente.toml``.
"""

import argparse
import json
import logging
import statistics
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import anthropic

from agente.arranque import DatosAgente, abrir_datos
from agente.bucle import Conversacion, Preparacion, preparar
from agente.configuracion import RAIZ, cargar_clave, leer_configuracion, leer_precio
from agente.ctrl import Registro
from evaluacion.calificador import (
    Contexto,
    ResultadoGrupo,
    calificar_pregunta,
    calificar_turno,
    resumir,
)
from evaluacion.conjunto import RUTA_CONGELADO, Conjunto, calcular_huella, cargar_conjunto

CARPETA_INFORMES = RAIZ / "datos" / "informes"
ORIGEN = "evaluacion"
PERCENTIL_90 = 9
MOTIVO_TOPE_CORRIDA = "Sin correr: se alcanzó el tope de costo de la corrida"

logger = logging.getLogger(__name__)


class SetCambiadoError(Exception):
    """El set o el producto no son los que se congelaron: la corrida no se califica."""


@dataclass
class Informe:
    """El resultado de una corrida.

    Attributes:
        fallas: motivos por pregunta corrida; vacío es correcta.
        costos: costo por pregunta, en dólares.
        lecturas_cache: tokens leídos de caché en toda la corrida.
        llamadas: llamadas a la API en toda la corrida.
        cortada: si el tope de la corrida dejó preguntas sin correr.
    """

    fallas: dict[str, tuple[str, ...]] = field(default_factory=dict)
    costos: dict[str, float] = field(default_factory=dict)
    lecturas_cache: int = 0
    llamadas: int = 0
    cortada: bool = False

    @property
    def costo_usd(self) -> float:
        """Costo total de la corrida."""
        return sum(self.costos.values())


def cargar_valores(conjunto: Conjunto, datos: DatosAgente) -> tuple[str, dict[str, Any]]:
    """Lee los valores esperados del set congelado y comprueba su huella.

    Args:
        conjunto: set dorado cargado de ``preguntas.yaml``.
        datos: datos verificados, con la huella del manifiesto del producto.

    Returns:
        La huella del set y las filas de cada referencia.

    Raises:
        SetCambiadoError: si el set o el producto cambiaron desde que se congeló.
    """
    congelado = json.loads(RUTA_CONGELADO.read_text(encoding="utf-8"))
    huella = calcular_huella(conjunto, datos.producto.sha256_manifiesto)
    if huella != congelado["huella"]:
        raise SetCambiadoError(
            f"Huella del set distinta: {huella[:12]} y la congelada {congelado['huella'][:12]}"
        )
    return huella, congelado["valores"]


def correr(
    cliente: Any,
    datos: DatosAgente,
    preparacion: Preparacion,
    contexto: Contexto,
    conjunto: Conjunto,
    registro: Registro,
    id_corrida: str,
    ids: Sequence[str] | None = None,
) -> Informe:
    """Corre las preguntas, una conversación por pregunta, y califica cada turno.

    Args:
        cliente: cliente de la Messages API.
        datos: datos verificados del agente.
        preparacion: sistema, herramientas y formato de la corrida.
        contexto: lo que el calificador necesita además del set.
        conjunto: set dorado.
        registro: base ``ctrl``.
        id_corrida: corrida abierta en ``ctrl``.
        ids: preguntas a correr; None corre todas.

    Returns:
        El informe de la corrida.
    """
    tope = preparacion.configuracion.topes.costo_por_corrida_usd
    preguntas = [p for p in conjunto.preguntas if ids is None or p.id in ids]
    informe = Informe()
    for pregunta in preguntas:
        if informe.costo_usd >= tope:
            informe.cortada = True
            informe.fallas[pregunta.id] = (MOTIVO_TOPE_CORRIDA,)
            continue
        conversacion = Conversacion(cliente, datos, preparacion)
        respuestas = []
        costo = 0.0
        for numero, turno in enumerate(pregunta.turnos, 1):
            resultado = conversacion.responder(turno.pregunta)
            respuesta = resultado.armado.respuesta
            respuestas.append(respuesta)
            motivos = calificar_turno(contexto, turno, respuesta)
            registro.registrar_turno(
                id_corrida, pregunta.id, numero, resultado.registrado, motivos
            )
            costo += resultado.registrado.costo_usd
            informe.llamadas += len(resultado.registrado.llamadas)
            informe.lecturas_cache += sum(
                llamada.tokens_lectura_cache for llamada in resultado.registrado.llamadas
            )
        informe.costos[pregunta.id] = costo
        informe.fallas[pregunta.id] = calificar_pregunta(contexto, pregunta, respuestas)
        estado = "correcta" if not informe.fallas[pregunta.id] else "falla"
        logger.info("%s %s, %.4f USD %s", pregunta.id, estado, costo, informe.fallas[pregunta.id])
    return informe


def armar_resultado(
    informe: Informe, resumen: dict[str, ResultadoGrupo], parcial: bool
) -> dict[str, Any]:
    """Arma el resumen que va en ``ctrl.corrida`` y en el informe.

    Args:
        informe: el informe de la corrida.
        resumen: aciertos por grupo de ``resumir``.
        parcial: si se corrió un subconjunto.

    Returns:
        Grupos, fallas y costos de la corrida.
    """
    costos = sorted(informe.costos.values())
    percentil = statistics.quantiles(costos, n=10)[PERCENTIL_90 - 1] if len(costos) > 1 else None
    return {
        "parcial": parcial,
        "cortada": informe.cortada,
        "grupos": {
            grupo: {"aciertos": r.aciertos, "total": r.total, "cumple": r.cumple}
            for grupo, r in resumen.items()
        },
        "fallas": {pid: list(m) for pid, m in informe.fallas.items() if m},
        "costo_usd": informe.costo_usd,
        "costo_por_pregunta_usd": {
            "promedio": statistics.fmean(costos) if costos else None,
            "p90": percentil,
        },
        "llamadas": informe.llamadas,
        "tokens_lectura_cache": informe.lecturas_cache,
    }


def elegir_preguntas(
    conjunto: Conjunto, preguntas: str | None, limite: int | None
) -> list[str] | None:
    """Traduce los argumentos a las preguntas que se corren.

    Args:
        conjunto: set dorado.
        preguntas: ids separados por coma.
        limite: cantidad de preguntas, desde la primera del set.

    Returns:
        Los ids a correr; None corre el set completo.

    Raises:
        ValueError: si el límite no está entre 1 y el tamaño del set.
    """
    if preguntas:
        return preguntas.split(",")
    total = len(conjunto.preguntas)
    if limite is None or limite == total:
        return None
    if not 1 <= limite <= total:
        raise ValueError(f"Límite inválido: {limite}, el set tiene {total} preguntas")
    return [pregunta.id for pregunta in conjunto.preguntas[:limite]]


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Corre el set dorado contra el agente.")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--preguntas", help="ids separados por coma; sin él, el set completo")
    grupo.add_argument("--limite", type=int, help="corre solo las primeras N preguntas del set")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Corre el set o un subconjunto y deja el informe.

    Args:
        argv: argumentos de la línea de comandos.

    Returns:
        0 si todas las preguntas corridas cumplen (el set completo: el umbral de cada grupo);
        1 si no.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    argumentos = _argumentos(argv)
    configuracion = leer_configuracion()
    precio = leer_precio(configuracion.modelo)
    cargar_clave()
    conjunto = cargar_conjunto()
    ids = elegir_preguntas(conjunto, argumentos.preguntas, argumentos.limite)
    datos = abrir_datos()
    huella_set, valores = cargar_valores(conjunto, datos)
    contexto = Contexto(datos.catalogo, datos.miembros, valores, conjunto.marca_testigo)
    preparacion = preparar(datos, configuracion, precio)
    registro = Registro()
    id_corrida = registro.abrir_corrida(
        ORIGEN,
        configuracion.modelo,
        configuracion.esfuerzo,
        anthropic.__version__,
        preparacion.huella,
        huella_set,
    )
    logger.info(
        "Corrida %s con %s en %s", id_corrida, configuracion.modelo, configuracion.esfuerzo
    )
    informe = correr(
        anthropic.Anthropic(), datos, preparacion, contexto, conjunto, registro, id_corrida, ids
    )
    resumen = resumir(conjunto, informe.fallas)
    resultado = armar_resultado(informe, resumen, ids is not None)
    registro.cerrar_corrida(id_corrida, informe.costo_usd, json.dumps(resultado))
    registro.cerrar()
    datos.conexion.close()
    CARPETA_INFORMES.mkdir(parents=True, exist_ok=True)
    cabecera = {
        "corrida": id_corrida,
        "fecha": datetime.now(UTC).isoformat(timespec="seconds"),
        "modelo": configuracion.modelo,
        "esfuerzo": configuracion.esfuerzo,
        "huella_set": huella_set,
        "huella_prompt": preparacion.huella,
    }
    texto = json.dumps({**cabecera, **resultado}, ensure_ascii=False, indent=2)
    (CARPETA_INFORMES / f"{id_corrida}.json").write_text(
        f"{texto}\n", encoding="utf-8", newline="\n"
    )
    for grupo, datos_grupo in resultado["grupos"].items():
        logger.info("%s: %d de %d", grupo, datos_grupo["aciertos"], datos_grupo["total"])
    logger.info("Costo %.4f USD; informe en %s", informe.costo_usd, CARPETA_INFORMES)
    if ids is not None:
        return 0 if not resultado["fallas"] else 1
    return 0 if all(r.cumple for r in resumen.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
