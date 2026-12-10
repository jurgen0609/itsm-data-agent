"""Sesión de preguntas en la consola: el agente responde con la cifra del reporte de P1.

Entradas  : las preguntas que escribe la persona, el producto gold, la configuración del agente
            y la clave de la API en ``.env``.
Salidas   : cada respuesta en pantalla, con cifra, definición, filtros, SQL y enlace; cada turno
            en ``datos/ctrl.duckdb``.
Ejecución : ``.venv/Scripts/python -m agente.cli``; una línea vacía termina. Una conversación
            admite repreguntas («¿Y por prioridad?»). Gasta API.
"""

import sys
from collections.abc import Callable
from typing import Any

import anthropic

from agente.arranque import DatosAgente, abrir_datos
from agente.bucle import Conversacion, Preparacion, preparar
from agente.configuracion import cargar_clave, leer_configuracion, leer_precio
from agente.ctrl import Registro
from agente.presentacion import presentar

ORIGEN = "cli"
INDICADOR = "> "
ID_CONVERSACION = "cli"


def conversar(
    cliente: Any,
    datos: DatosAgente,
    preparacion: Preparacion,
    registro: Registro,
    leer: Callable[[str], str] = input,
    escribir: Callable[[str], None] = print,
) -> int:
    """Responde preguntas hasta una línea vacía o el fin de la entrada.

    Args:
        cliente: cliente de la Messages API.
        datos: datos verificados del agente.
        preparacion: sistema, herramientas y formato.
        registro: base ``ctrl``.
        leer: de dónde sale cada pregunta.
        escribir: dónde va cada respuesta.

    Returns:
        Los turnos respondidos.
    """
    configuracion = preparacion.configuracion
    id_corrida = registro.abrir_corrida(
        ORIGEN,
        configuracion.modelo,
        configuracion.esfuerzo,
        anthropic.__version__,
        preparacion.huella,
    )
    conversacion = Conversacion(cliente, datos, preparacion)
    costo = 0.0
    turno = 0
    while True:
        try:
            pregunta = leer(INDICADOR).strip()
        except EOFError:
            break
        if not pregunta:
            break
        turno += 1
        resultado = conversacion.responder(pregunta)
        registro.registrar_turno(id_corrida, ID_CONVERSACION, turno, resultado.registrado)
        costo += resultado.registrado.costo_usd
        escribir(presentar(datos.catalogo, resultado.armado))
    registro.cerrar_corrida(id_corrida, costo, None)
    return turno


def main() -> int:
    """Abre la sesión con el cliente real de la API.

    Returns:
        0 al terminar.
    """
    configuracion = leer_configuracion()
    precio = leer_precio(configuracion.modelo)
    cargar_clave()
    datos = abrir_datos()
    preparacion = preparar(datos, configuracion, precio)
    registro = Registro()
    try:
        conversar(anthropic.Anthropic(), datos, preparacion, registro)
    finally:
        registro.cerrar()
        datos.conexion.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
