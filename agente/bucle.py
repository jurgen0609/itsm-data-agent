"""Conduce una conversación con el modelo: llamadas, herramientas, topes y guardia de números.

Entradas  : un cliente de la Messages API (el del SDK o un doble en las pruebas), los datos
            verificados, la configuración y el precio del modelo.
Salidas   : por cada turno, la respuesta armada para el calificador y lo que queda en ``ctrl``.

Bucle propio sobre la Messages API (ADR 0001): sin streaming, pensamiento adaptativo, esfuerzo
y formato de salida en ``output_config``, sin ``temperature`` ni prefill. El historial solo se
agrega: el reintento de la guardia va como mensaje ``role: "system"`` nuevo y la respuesta
rechazada no se envía. Un turno cortado devuelve la conversación al punto anterior al turno, así
el prefijo en caché y los bloques de pensamiento siguen válidos.
"""

import json
import time
from dataclasses import dataclass
from typing import Any

import anthropic

from agente.arranque import DatosAgente
from agente.configuracion import Configuracion, Precio
from agente.costo import calcular_costo, leer_tokens
from agente.ctrl import Intento, Llamada, TurnoRegistrado
from agente.herramientas import Ejecucion, Herramientas, a_json, definir_herramientas
from agente.prompt import calcular_huella, construir_sistema
from agente.respuesta import (
    Armado,
    Citada,
    SalidaInvalidaError,
    armar,
    definir_formato,
    detectar_idioma,
    leer_salida,
    limpiar_salida,
    mensaje_idioma,
    mensaje_reintento,
    mensaje_sin_citas,
    numeros_admitidos,
    resolver_citas,
    revisar_salida,
    sin_respuesta,
)
from evaluacion.conjunto import TIPO_CIFRA

MILISEGUNDOS = 1000
# Correcciones por turno de una respuesta final que no pasa la revisión; cuentan como llamadas.
MAXIMO_CORRECCIONES = 2
CORRECCION_NUMEROS = "numeros"
CORRECCION_SIN_CITAS = "sin_citas"
CORRECCION_IDIOMA = "idioma"
CACHE_EFIMERA = {"type": "ephemeral"}
IDIOMA_INICIAL = "es"
FIN_DE_TURNO = "end_turn"
USO_DE_HERRAMIENTA = "tool_use"
RECHAZO = "refusal"
TOPE_LLAMADAS = "tope_llamadas"
TOPE_COSTO = "tope_costo"
SALIDA_INVALIDA = "salida_invalida"
ERROR_API = "error_api"
# Lo que ve la persona cuando el turno se corta, por motivo e idioma.
MENSAJES_CORTE = {
    RECHAZO: {
        "es": "No puedo responder esta pregunta.",
        "en": "I can't answer this question.",
    },
    TOPE_LLAMADAS: {
        "es": "La pregunta necesitó más pasos de los permitidos; prueba con una más concreta.",
        "en": "The question needed more steps than allowed; try a more specific one.",
    },
    TOPE_COSTO: {
        "es": "La pregunta superó el costo permitido por pregunta; prueba con una más concreta.",
        "en": "The question went over the cost allowed per question; try a more specific one.",
    },
}
MENSAJE_CORTE_GENERAL = {
    "es": "No pude completar la respuesta. Vuelve a intentarlo.",
    "en": "I couldn't complete the answer. Please try again.",
}


@dataclass(frozen=True)
class Preparacion:
    """Lo fijo de cada llamada, igual para todas las conversaciones de una corrida.

    Attributes:
        configuracion: modelo, esfuerzo y topes.
        precio: precio del modelo.
        sistema: texto del sistema.
        herramientas: definiciones de las herramientas, ordenadas.
        formato: esquema de la respuesta final.
        huella: huella de sistema, herramientas y formato.
    """

    configuracion: Configuracion
    precio: Precio
    sistema: str
    herramientas: list[dict[str, Any]]
    formato: dict[str, Any]
    huella: str


@dataclass(frozen=True)
class ResultadoTurno:
    """Lo que deja un turno.

    Attributes:
        armado: la respuesta para el calificador y para mostrar.
        registrado: lo que se guarda en ``ctrl``.
    """

    armado: Armado
    registrado: TurnoRegistrado


def preparar(datos: DatosAgente, configuracion: Configuracion, precio: Precio) -> Preparacion:
    """Arma el sistema, las herramientas y el formato una sola vez.

    Args:
        datos: datos verificados del agente.
        configuracion: modelo, esfuerzo y topes.
        precio: precio del modelo.

    Returns:
        La preparación compartida por las conversaciones.
    """
    sistema = construir_sistema(datos)
    herramientas = definir_herramientas(datos, configuracion.topes.filas_por_consulta)
    formato = definir_formato(datos.catalogo)
    huella = calcular_huella(sistema, herramientas, formato)
    return Preparacion(configuracion, precio, sistema, herramientas, formato, huella)


def _intento(nombre: str, entrada: dict[str, Any], ejecucion: Ejecucion) -> Intento:
    hecha = ejecucion.consulta
    error = json.loads(ejecucion.contenido)["error"] if ejecucion.es_error else None
    return Intento(
        herramienta=nombre,
        entrada=a_json(entrada),
        id_consulta=hecha.id_consulta if hecha else None,
        metrica=entrada.get("metrica"),
        sql=ejecucion.sql,
        parametros=a_json(list(hecha.compilado.parametros)) if hecha else None,
        filas=len(hecha.filas) if hecha else None,
        filas_totales=hecha.filas_totales if hecha else None,
        duracion_ms=ejecucion.duracion_ms,
        error=error,
    )


def _respuesta_json(armado: Armado, correcciones: list[str], guardia: list[str]) -> str:
    respuesta = armado.respuesta
    citas = [
        {
            "id_consulta": citada.consulta.id_consulta,
            "destacar": citada.destacar,
            "herramienta": citada.consulta.herramienta,
            "metrica": citada.consulta.consulta.metrica if citada.consulta.consulta else None,
        }
        for citada in armado.citadas
    ]
    return a_json(
        {
            "tipo": respuesta.tipo,
            "idioma": respuesta.idioma,
            "citas": citas,
            "descartadas": list(armado.descartadas),
            "consultas_ejecutadas": respuesta.consultas_ejecutadas,
            "supuestos": list(respuesta.supuestos),
            "texto": respuesta.texto,
            "correcciones": correcciones,
            "guardia": guardia,
        }
    )


class Conversacion:
    """Una conversación con repreguntas: conserva el historial y numera sus consultas."""

    def __init__(self, cliente: Any, datos: DatosAgente, preparacion: Preparacion) -> None:
        """Abre una conversación vacía.

        Args:
            cliente: cliente de la Messages API, con ``messages.create``.
            datos: datos verificados del agente.
            preparacion: lo fijo de cada llamada.
        """
        self.cliente = cliente
        self.datos = datos
        self.preparacion = preparacion
        self.herramientas = Herramientas(datos, preparacion.configuracion.topes.filas_por_consulta)
        self.mensajes: list[dict[str, Any]] = []
        self.idioma = IDIOMA_INICIAL
        self.pregunta = ""

    # Llamada a la API

    def _peticion(self) -> dict[str, Any]:
        preparacion = self.preparacion
        configuracion = preparacion.configuracion
        return {
            "model": configuracion.modelo,
            "max_tokens": configuracion.topes.max_tokens,
            # Punto de corte al final del sistema: herramientas y sistema quedan en caché entre
            # conversaciones; el de nivel superior cubre la cola de esta conversación.
            "system": [
                {"type": "text", "text": preparacion.sistema, "cache_control": CACHE_EFIMERA}
            ],
            "tools": preparacion.herramientas,
            "tool_choice": {"type": "auto"},
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": configuracion.esfuerzo, "format": preparacion.formato},
            "cache_control": CACHE_EFIMERA,
            "messages": list(self.mensajes),
        }

    def _llamar(self) -> tuple[Any, Llamada]:
        inicio = time.perf_counter()
        respuesta = self.cliente.messages.create(**self._peticion())
        latencia = (time.perf_counter() - inicio) * MILISEGUNDOS
        tokens = leer_tokens(respuesta.usage)
        pedidas = tuple(b.name for b in respuesta.content if b.type == USO_DE_HERRAMIENTA)
        llamada = Llamada(
            id_peticion=getattr(respuesta, "_request_id", None),
            stop_reason=respuesta.stop_reason,
            tokens_entrada=tokens.entrada,
            tokens_salida=tokens.salida,
            tokens_escritura_cache=tokens.escritura_cache,
            tokens_lectura_cache=tokens.lectura_cache,
            costo_usd=calcular_costo(tokens, self.preparacion.precio),
            latencia_ms=latencia,
            herramientas=pedidas,
            respuesta=respuesta.model_dump_json(),
        )
        return respuesta, llamada

    # Herramientas

    def _ejecutar_herramientas(self, respuesta: Any, intentos: list[Intento]) -> None:
        resultados = []
        for bloque in respuesta.content:
            if bloque.type != USO_DE_HERRAMIENTA:
                continue
            ejecucion = self.herramientas.ejecutar(bloque.name, dict(bloque.input))
            intentos.append(_intento(bloque.name, dict(bloque.input), ejecucion))
            resultados.append(
                {
                    "type": "tool_result",
                    "tool_use_id": bloque.id,
                    "content": ejecucion.contenido,
                    "is_error": ejecucion.es_error,
                }
            )
        # Todos los resultados van juntos en un solo mensaje, como pide la API.
        self.mensajes.append({"role": "user", "content": resultados})

    # Turno

    def responder(self, pregunta: str) -> ResultadoTurno:
        """Responde un turno de la conversación.

        Args:
            pregunta: lo que escribió la persona.

        Returns:
            La respuesta armada y su registro, también si el turno se cortó.

        Raises:
            anthropic.BadRequestError: si la API rechaza la petición, que es un error del código.
        """
        topes = self.preparacion.configuracion.topes
        inicio = time.perf_counter()
        mensajes_previos = len(self.mensajes)
        self.pregunta = pregunta
        consultas_previas = len(self.herramientas.consultas)
        self.mensajes.append({"role": "user", "content": pregunta})
        llamadas: list[Llamada] = []
        intentos: list[Intento] = []
        guardia: list[str] = []
        correcciones: list[str] = []
        motivo = None
        salida = None
        while salida is None:
            costo = sum(llamada.costo_usd for llamada in llamadas)
            if len(llamadas) >= topes.llamadas_por_pregunta:
                motivo = TOPE_LLAMADAS
                break
            if costo >= topes.costo_por_pregunta_usd:
                motivo = TOPE_COSTO
                break
            try:
                respuesta, llamada = self._llamar()
            except (anthropic.APIConnectionError, anthropic.RateLimitError) as error:
                motivo = f"{ERROR_API}: {type(error).__name__}"
                break
            except anthropic.InternalServerError as error:
                motivo = f"{ERROR_API}: {error.status_code}"
                break
            llamadas.append(llamada)
            if respuesta.stop_reason == USO_DE_HERRAMIENTA:
                self.mensajes.append({"role": "assistant", "content": respuesta.content})
                self._ejecutar_herramientas(respuesta, intentos)
                continue
            if respuesta.stop_reason != FIN_DE_TURNO:
                motivo = respuesta.stop_reason or ERROR_API
                break
            salida, motivo = self._revisar(respuesta, correcciones, guardia)
            if motivo:
                break
        consultas_turno = len(self.herramientas.consultas) - consultas_previas
        if motivo or salida is None:
            # El turno cortado no deja rastro en la conversación: el prefijo sigue intacto.
            del self.mensajes[mensajes_previos:]
            mensaje = MENSAJES_CORTE.get(motivo or "", MENSAJE_CORTE_GENERAL)[self.idioma]
            armado = sin_respuesta(self.idioma, consultas_turno, mensaje)
        else:
            self.idioma = salida["idioma"]
            armado = armar(salida, self.herramientas.consultas, consultas_turno)
        registrado = TurnoRegistrado(
            texto=pregunta,
            idioma=armado.respuesta.idioma,
            tipo=armado.respuesta.tipo,
            costo_usd=sum(llamada.costo_usd for llamada in llamadas),
            latencia_ms=(time.perf_counter() - inicio) * MILISEGUNDOS,
            motivo_corte=motivo,
            respuesta=_respuesta_json(armado, correcciones, guardia),
            llamadas=tuple(llamadas),
            intentos=tuple(intentos),
        )
        return ResultadoTurno(armado, registrado)

    def _corregir(self, avisos: list[str]) -> None:
        # Una respuesta rechazada no se envía. Si la anterior también lo fue, su aviso queda al
        # final sin respuesta y se reemplaza: la API no admite dos mensajes de sistema seguidos.
        if self.mensajes and self.mensajes[-1]["role"] == "system":
            self.mensajes.pop()
        self.mensajes.append({"role": "system", "content": " ".join(avisos)})

    def _revisar(
        self, respuesta: Any, correcciones: list[str], guardia: list[str]
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Lee la respuesta final y la revisa; pide una corrección hasta el máximo por turno.

        Revisa que el idioma sea el de la pregunta, que una respuesta de tipo cifra cite al
        menos una consulta válida y que sus números salgan de lo citado (la guardia).

        Args:
            respuesta: el mensaje con ``end_turn``.
            correcciones: motivos de las correcciones pedidas en el turno; se llena aquí.
            guardia: números sueltos que encontró la guardia; se llena aquí.

        Returns:
            La salida aceptada (None si toca corregir) y el motivo de corte, si lo hay.
        """
        texto = "".join(b.text for b in respuesta.content if b.type == "text")
        try:
            salida = leer_salida(texto)
        except SalidaInvalidaError:
            return None, SALIDA_INVALIDA
        citadas, _ = resolver_citas(salida["citas"], self.herramientas.consultas)
        admitidos = self._admitidos(citadas)
        sueltos = revisar_salida(salida, admitidos)
        avisos, motivos = [], []
        esperado = detectar_idioma(self.pregunta)
        if esperado and salida["idioma"] != esperado:
            avisos.append(mensaje_idioma(esperado))
            motivos.append(CORRECCION_IDIOMA)
        if salida["tipo"] == TIPO_CIFRA and not citadas:
            avisos.append(mensaje_sin_citas())
            motivos.append(CORRECCION_SIN_CITAS)
        if sueltos:
            avisos.append(mensaje_reintento(sueltos))
            motivos.append(CORRECCION_NUMEROS)
            guardia.extend(sueltos)
        if avisos and len(correcciones) < MAXIMO_CORRECCIONES:
            correcciones.append("+".join(motivos))
            self._corregir(avisos)
            return None, None
        self.mensajes.append({"role": "assistant", "content": respuesta.content})
        return limpiar_salida(salida, admitidos), None

    def _admitidos(self, citadas: tuple[Citada, ...]) -> set[float]:
        catalogo = self.datos.catalogo
        fechas = (
            self.datos.primer_dia,
            catalogo.fin_del_dato,
            *catalogo.periodo_representativo.values(),
        )
        return numeros_admitidos(catalogo, citadas, fechas)
