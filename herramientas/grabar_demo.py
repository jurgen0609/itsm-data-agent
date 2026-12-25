"""Graba una sesión en vivo de la CLI y la dibuja como una terminal: el video y su póster.

Entradas  : las preguntas de ``PREGUNTAS``, la clave de la API en ``.env`` y el producto gold; la
            fuente de ``--fuente`` y ``ffmpeg`` en el PATH.
Salidas   : ``datos/demo.json`` con lo que imprimió la CLI y cuánto tardó cada turno;
            ``docs/video/demo.mp4`` y ``docs/img/demo-poster.png``.
Ejecución : ``.venv/Scripts/python -m herramientas.grabar_demo``, con el grupo ``video``
            instalado; gasta API. Con ``--dibujar`` repite solo el dibujo, sin API.

La espera de cada respuesta es la real; el tiempo de lectura se reparte por líneas hasta completar
``DURACION_SEGUNDOS`` (ADR 0008).
"""

import argparse
import json
import logging
import shutil
import subprocess
import sys
import textwrap
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic
from PIL import Image, ImageDraw, ImageFont

from agente.arranque import abrir_datos
from agente.bucle import preparar
from agente.cli import INDICADOR, conversar
from agente.configuracion import RAIZ, cargar_clave, leer_configuracion, leer_precio
from agente.ctrl import Registro

PREGUNTAS = (
    "¿Cuál era el backlog al 31 de mayo de 2016?",
    "¿Y por prioridad?",
    "What share of the time is spent waiting?",
)
COMANDO = ".venv/Scripts/python -m agente.cli"
RUTA_SESION = RAIZ / "datos" / "demo.json"
RUTA_VIDEO = RAIZ / "docs" / "video" / "demo.mp4"
RUTA_POSTER = RAIZ / "docs" / "img" / "demo-poster.png"
FUENTE = Path("C:/Windows/Fonts/CascadiaMono.ttf")

DURACION_SEGUNDOS = 65
CUADROS_POR_SEGUNDO = 10
SEGUNDOS_INICIO = 1.0
CARACTERES_POR_CUADRO = 2

ANCHO, ALTO = 1920, 1080
TAMANO_POSTER = (1280, 720)
MARGEN = 40
ALTO_LINEA = 28
TAMANO_FUENTE = 20.5
ANCHO_CARACTER = 12
COLUMNAS = (ANCHO - 2 * MARGEN) // ANCHO_CARACTER
FILAS = (ALTO - 2 * MARGEN) // ALTO_LINEA

FONDO = (16, 17, 22)
BLANCO = (255, 255, 255)
TEXTO = (219, 220, 225)
GRIS = (130, 135, 143)
AZUL = (159, 181, 204)
AMBAR = (235, 194, 97)
ROJO = (224, 105, 87)
PREFIJOS_SUPUESTO = ("Supuesto:", "Assumption:")

type Tramo = tuple[str, tuple[int, int, int]]
type Linea = list[Tramo]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Escena:
    """Una pantalla fija del video.

    Attributes:
        lineas: lo escrito hasta ese momento, ya partido al ancho de la terminal.
        cuadros: cuántos cuadros dura.
    """

    lineas: list[Linea]
    cuadros: int


# Sesión en vivo


def grabar_sesion() -> list[dict[str, Any]]:
    """Corre la CLI con las preguntas de la demo y mide cada respuesta.

    Returns:
        Por turno, la pregunta, lo que imprimió la CLI y los segundos que tardó.
    """
    configuracion = leer_configuracion()
    precio = leer_precio(configuracion.modelo)
    cargar_clave()
    datos = abrir_datos()
    preparacion = preparar(datos, configuracion, precio)
    registro = Registro()
    pendientes = iter(PREGUNTAS)
    turnos: list[dict[str, Any]] = []

    def leer(_indicador: str) -> str:
        pregunta = next(pendientes, "")
        turnos.append({"pregunta": pregunta, "inicio": time.perf_counter()})
        return pregunta

    def escribir(respuesta: str) -> None:
        turno = turnos[-1]
        turno["segundos"] = round(time.perf_counter() - turno.pop("inicio"), 1)
        turno["respuesta"] = respuesta

    try:
        conversar(anthropic.Anthropic(), datos, preparacion, registro, leer, escribir)
    finally:
        registro.cerrar()
        datos.conexion.close()
    return [turno for turno in turnos if turno["pregunta"]]


# Texto de la terminal


def _partir(texto: str, color: tuple[int, int, int]) -> list[Linea]:
    # La terminal corta una URL en el borde; el texto corrido se parte entre palabras.
    if "https://" in texto:
        trozos = [texto[i : i + COLUMNAS] for i in range(0, len(texto), COLUMNAS)]
    else:
        trozos = textwrap.wrap(texto, COLUMNAS, drop_whitespace=False) or [""]
    return [[(trozo, color)] for trozo in trozos]


def _color(linea: str, *, es_titular: bool, en_sql: bool) -> tuple[int, int, int]:
    if es_titular:
        return AMBAR
    if en_sql:
        return AZUL
    if "https://" in linea or linea.startswith(PREFIJOS_SUPUESTO):
        return GRIS
    return TEXTO


def colorear_respuesta(respuesta: str) -> list[Linea]:
    """Parte una respuesta al ancho de la terminal y le da color a cada línea.

    Args:
        respuesta: lo que imprimió la CLI.

    Returns:
        Las líneas con su color: la cifra, el SQL, el enlace y los supuestos se distinguen.
    """
    lineas: list[Linea] = []
    en_sql = False
    # Un bloque con SQL es una cita, y su primera línea es la cifra o el encabezado de la tabla.
    for bloque in respuesta.split("\n\n"):
        es_cita = "\nSELECT" in bloque or "\nWITH " in bloque
        for posicion, linea in enumerate(bloque.split("\n")):
            en_sql = en_sql or linea.startswith(("SELECT", "WITH "))
            es_titular = es_cita and posicion == 0
            lineas += _partir(linea, _color(linea, es_titular=es_titular, en_sql=en_sql))
            en_sql = en_sql and not linea.endswith(";")
        lineas.append([("", TEXTO)])
    return lineas


# Escenas


def _tecleo(previas: list[Linea], indicador: Tramo, texto: str) -> list[Escena]:
    pasos = [*range(0, len(texto), CARACTERES_POR_CUADRO), len(texto)]
    return [Escena([*previas, [indicador, (f"{texto[:n]}█", BLANCO)]], 1) for n in pasos]


def armar_escenas(turnos: list[dict[str, Any]]) -> tuple[list[Escena], int]:
    """Ordena el video: el comando, cada pregunta tecleada, su espera real y su lectura.

    Args:
        turnos: la sesión grabada.

    Returns:
        Las escenas y la posición de la que sirve de póster, la primera respuesta completa.

    Raises:
        ValueError: si las esperas y el tecleo no dejan tiempo de lectura.
    """
    inicio: Tramo = ("$ ", GRIS)
    indicador: Tramo = (INDICADOR, ROJO)
    respuestas = [colorear_respuesta(turno["respuesta"]) for turno in turnos]
    escenas = [Escena([[inicio, ("█", BLANCO)]], round(SEGUNDOS_INICIO * CUADROS_POR_SEGUNDO))]
    escenas += _tecleo([], inicio, COMANDO)
    lineas: list[Linea] = [[inicio, (COMANDO, TEXTO)]]
    lecturas = []
    for turno, respuesta in zip(turnos, respuestas, strict=True):
        escenas += _tecleo(lineas, indicador, turno["pregunta"])
        lineas = [*lineas, [indicador, (turno["pregunta"], BLANCO)], [("", TEXTO)]]
        escenas.append(Escena(lineas, round(turno["segundos"] * CUADROS_POR_SEGUNDO)))
        lineas = [*lineas, *respuesta]
        lecturas.append(len(escenas))
        escenas.append(Escena([*lineas, [indicador, ("█", BLANCO)]], 0))

    libres = DURACION_SEGUNDOS * CUADROS_POR_SEGUNDO - sum(e.cuadros for e in escenas)
    if libres <= 0:
        raise ValueError(f"Duración inválida: {DURACION_SEGUNDOS} s no alcanza para la sesión")
    total = sum(len(respuesta) for respuesta in respuestas)
    for posicion, respuesta in zip(lecturas, respuestas, strict=True):
        escenas[posicion] = Escena(escenas[posicion].lineas, libres * len(respuesta) // total)
    return escenas, lecturas[0]


# Dibujo


def dibujar(lineas: list[Linea], fuente: ImageFont.FreeTypeFont) -> Image.Image:
    """Dibuja las últimas líneas que entran en la terminal.

    Args:
        lineas: todo lo escrito hasta ese momento.
        fuente: fuente de ancho fijo.

    Returns:
        La imagen del cuadro.
    """
    imagen = Image.new("RGB", (ANCHO, ALTO), FONDO)
    lienzo = ImageDraw.Draw(imagen)
    for fila, linea in enumerate(lineas[-FILAS:]):
        columna = 0
        for texto, color in linea:
            posicion = (MARGEN + columna * ANCHO_CARACTER, MARGEN + fila * ALTO_LINEA)
            lienzo.text(posicion, texto, fill=color, font=fuente)
            columna += len(texto)
    return imagen


def generar_cuadros(escenas: list[Escena], fuente: ImageFont.FreeTypeFont) -> Iterator[bytes]:
    """Entrega los cuadros del video en RGB, uno por uno.

    Args:
        escenas: las escenas en orden.
        fuente: fuente de ancho fijo.

    Yields:
        Los bytes de cada cuadro.
    """
    for escena in escenas:
        cuadro = dibujar(escena.lineas, fuente).tobytes()
        for _ in range(escena.cuadros):
            yield cuadro


def escribir_video(cuadros: Iterator[bytes], ruta: Path) -> None:
    """Codifica los cuadros en H.264, con el índice al inicio para verlo mientras descarga.

    Args:
        cuadros: cuadros en RGB.
        ruta: archivo de destino.

    Raises:
        FileNotFoundError: si ffmpeg no está en el PATH.
        subprocess.CalledProcessError: si ffmpeg falla.
    """
    ejecutable = shutil.which("ffmpeg")
    if ejecutable is None:
        raise FileNotFoundError("No se encontró ffmpeg en el PATH")
    orden = [ejecutable, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24"]
    orden += ["-s", f"{ANCHO}x{ALTO}", "-r", str(CUADROS_POR_SEGUNDO), "-i", "-"]
    orden += ["-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p"]
    orden += ["-movflags", "+faststart", str(ruta)]
    with subprocess.Popen(orden, stdin=subprocess.PIPE) as proceso:
        for cuadro in cuadros:
            proceso.stdin.write(cuadro)
        proceso.stdin.close()
        codigo = proceso.wait()
    if codigo:
        raise subprocess.CalledProcessError(codigo, orden)


def main() -> int:
    """Graba la sesión si hace falta y escribe el video y el póster.

    Returns:
        0 al terminar.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--dibujar", action="store_true", help="usa la sesión ya grabada")
    analizador.add_argument("--fuente", type=Path, default=FUENTE, help="fuente de ancho fijo")
    argumentos = analizador.parse_args()
    if not argumentos.dibujar:
        texto = json.dumps(grabar_sesion(), ensure_ascii=False, indent=2)
        RUTA_SESION.write_text(f"{texto}\n", encoding="utf-8", newline="\n")
    turnos = json.loads(RUTA_SESION.read_text(encoding="utf-8"))
    fuente = ImageFont.truetype(str(argumentos.fuente), TAMANO_FUENTE)
    escenas, poster = armar_escenas(turnos)
    escribir_video(generar_cuadros(escenas, fuente), RUTA_VIDEO)
    imagen = dibujar(escenas[poster].lineas, fuente)
    imagen.resize(TAMANO_POSTER, Image.Resampling.LANCZOS).save(RUTA_POSTER, optimize=True)
    cuadros = sum(escena.cuadros for escena in escenas)
    logger.info("Escritos %d cuadros en %s", cuadros, RUTA_VIDEO)
    return 0


if __name__ == "__main__":
    sys.exit(main())
