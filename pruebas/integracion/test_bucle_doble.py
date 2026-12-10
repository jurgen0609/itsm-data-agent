"""Pruebas del bucle con un doble de la API: sin red y sin gasto, sobre el producto gold.

Entradas  : ``datos/gold.duckdb`` y su manifiesto, la configuración del agente y mensajes del SDK
            armados a mano.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

import copy
import json
from dataclasses import replace
from itertools import count

import anthropic
import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage

from agente.arranque import abrir_datos
from agente.bucle import Conversacion, preparar
from agente.cli import conversar as sesion
from agente.configuracion import leer_configuracion, leer_precio
from agente.ctrl import Registro
from agente.respuesta import TIPO_SIN_RESPUESTA
from evaluacion.calificador import Contexto, calificar_pregunta
from evaluacion.conjunto import cargar_conjunto
from evaluacion.correr import SetCambiadoError, armar_resultado, cargar_valores, correr
from herramientas.congelar_set import leer_valores
from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RUTA_CONFIGURACION,
    leer_producto,
)

RUTA_BASE = CARPETA_DATOS / NOMBRE_BASE
RUTA_MANIFIESTO = CARPETA_DATOS / leer_producto(RUTA_CONFIGURACION).version / NOMBRE_MANIFIESTO
pytestmark = pytest.mark.skipif(
    not (RUTA_MANIFIESTO.is_file() and RUTA_BASE.is_file()),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)

CONJUNTO = cargar_conjunto()
CONFIGURACION = leer_configuracion()
PRECIO = leer_precio(CONFIGURACION.modelo)
K1 = {
    "metrica": "K1",
    "agrupacion": [],
    "filtros": [],
    "rol_fecha": None,
    "desde": None,
    "hasta": None,
    "fecha_corte": None,
    "orden": "natural",
}
IDS = count(1)


# Doble de la API


class Mensajes:
    """Devuelve respuestas en orden y guarda cada petición tal como llegó."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.peticiones = []

    def create(self, **peticion):
        self.peticiones.append(copy.deepcopy(peticion))
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


class Cliente:
    def __init__(self, *respuestas):
        self.messages = Mensajes(respuestas)


def mensaje(stop_reason, *bloques, salida=50, entrada=100, lectura=0):
    return Message(
        id=f"msg_{next(IDS)}",
        type="message",
        role="assistant",
        model=CONFIGURACION.modelo,
        content=list(bloques),
        stop_reason=stop_reason,
        stop_sequence=None,
        usage=Usage(
            input_tokens=entrada,
            output_tokens=salida,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=lectura,
        ),
    )


def herramienta(nombre, entrada):
    return ToolUseBlock(id=f"toolu_{next(IDS)}", type="tool_use", name=nombre, input=entrada)


def pensamiento():
    return ThinkingBlock(type="thinking", thinking="", signature="firma-de-prueba")


def final(citas=(), texto="", tipo="cifra", idioma="es", supuestos=()):
    salida = {
        "tipo": tipo,
        "idioma": idioma,
        "citas": [{"id_consulta": i, "destacar": d} for i, d in citas],
        "supuestos": list(supuestos),
        "texto": texto,
    }
    return mensaje("end_turn", TextBlock(type="text", text=json.dumps(salida)))


def consulta_k1(**cambios):
    return mensaje("tool_use", pensamiento(), herramienta("consultar_metrica", {**K1, **cambios}))


# Fixtures


@pytest.fixture(scope="module")
def datos():
    abiertos = abrir_datos()
    yield abiertos
    abiertos.conexion.close()


@pytest.fixture(scope="module")
def preparacion(datos):
    return preparar(datos, CONFIGURACION, PRECIO)


@pytest.fixture(scope="module")
def contexto(datos):
    valores = leer_valores(datos.conexion, CONJUNTO)
    return Contexto(datos.catalogo, datos.miembros, valores, CONJUNTO.marca_testigo)


def conversar(datos, preparacion, *respuestas):
    cliente = Cliente(*respuestas)
    return Conversacion(cliente, datos, preparacion), cliente.messages


def pregunta(identificador):
    return next(p for p in CONJUNTO.preguntas if p.id == identificador)


# Pruebas


def test_una_vuelta_con_herramienta(datos, preparacion, contexto):
    conversacion, api = conversar(
        datos, preparacion, consulta_k1(), final([("c1", "numerador")], "Esta es la cifra.")
    )
    resultado = conversacion.responder("¿Cuántos incidentes cumplieron el SLA?")
    assert calificar_pregunta(contexto, pregunta("N03"), [resultado.armado.respuesta]) == ()
    roles = [m["role"] for m in conversacion.mensajes]
    assert roles == ["user", "assistant", "user", "assistant"]
    resultado_herramienta = api.peticiones[1]["messages"][2]["content"][0]
    assert resultado_herramienta["type"] == "tool_result"
    assert resultado_herramienta["is_error"] is False
    registrado = resultado.registrado
    assert len(registrado.llamadas) == 2
    assert registrado.intentos[0].id_consulta == "c1"
    assert registrado.motivo_corte is None


def test_la_peticion_lleva_cache_pensamiento_y_esfuerzo(datos, preparacion):
    conversacion, api = conversar(datos, preparacion, final(tipo="fuera_de_alcance"))
    conversacion.responder("¿Cuánto costó?")
    peticion = api.peticiones[0]
    assert peticion["model"] == "claude-haiku-5-5"
    assert peticion["cache_control"] == {"type": "ephemeral"}
    assert peticion["system"][-1]["cache_control"] == {"type": "ephemeral"}
    assert peticion["thinking"] == {"type": "adaptive"}
    assert peticion["output_config"]["effort"] == "low"
    assert peticion["output_config"]["format"]["type"] == "json_schema"
    assert all(definicion["strict"] for definicion in peticion["tools"])
    assert "temperature" not in peticion
    assert [t["name"] for t in peticion["tools"]] == sorted(t["name"] for t in peticion["tools"])


def test_varias_herramientas_en_un_mensaje(datos, preparacion):
    varias = mensaje(
        "tool_use",
        herramienta("listar_metricas", {"metrica": "K1"}),
        herramienta("estado_del_dato", {}),
    )
    conversacion, api = conversar(datos, preparacion, varias, final([("c1", "eventos_raw")]))
    resultado = conversacion.responder("¿Cuántos eventos tiene RAW?")
    resultados = api.peticiones[1]["messages"][-1]["content"]
    assert [r["type"] for r in resultados] == ["tool_result", "tool_result"]
    assert resultado.armado.respuesta.consultas_ejecutadas == 1


def test_tope_de_llamadas(datos, preparacion):
    vueltas = [mensaje("tool_use", herramienta("listar_metricas", {"metrica": None}))] * 7
    conversacion, _ = conversar(datos, preparacion, *vueltas)
    resultado = conversacion.responder("¿?")
    assert resultado.registrado.motivo_corte == "tope_llamadas"
    assert len(resultado.registrado.llamadas) == CONFIGURACION.topes.llamadas_por_pregunta
    assert resultado.armado.respuesta.tipo == TIPO_SIN_RESPUESTA
    assert conversacion.mensajes == []


def test_tope_de_costo(datos, preparacion):
    # 50,000 tokens de salida a 0.50 por millón: 0.025, sobre el tope de 0.02 por pregunta.
    conversacion, _ = conversar(
        datos, preparacion, mensaje("tool_use", herramienta("estado_del_dato", {}), salida=50_000)
    )
    resultado = conversacion.responder("¿?")
    assert resultado.registrado.motivo_corte == "tope_costo"
    assert len(resultado.registrado.llamadas) == 1


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_corte_devuelve_la_conversacion(datos, preparacion, stop_reason):
    conversacion, _ = conversar(
        datos, preparacion, consulta_k1(), mensaje(stop_reason, TextBlock(type="text", text="{"))
    )
    resultado = conversacion.responder("¿Cuántos incidentes cumplieron el SLA?")
    assert resultado.registrado.motivo_corte == stop_reason
    assert resultado.armado.respuesta.tipo == TIPO_SIN_RESPUESTA
    assert resultado.armado.respuesta.consultas_ejecutadas == 1
    assert conversacion.mensajes == []


def test_refusal_da_mensaje_fijo(datos, preparacion):
    conversacion, _ = conversar(datos, preparacion, mensaje("refusal"))
    resultado = conversacion.responder("¿?")
    assert resultado.armado.respuesta.texto == "No puedo responder esta pregunta."


def test_salida_invalida(datos, preparacion):
    conversacion, _ = conversar(
        datos, preparacion, mensaje("end_turn", TextBlock(type="text", text="hola"))
    )
    assert conversacion.responder("¿?").registrado.motivo_corte == "salida_invalida"


def test_error_de_conexion_corta_el_turno(datos, preparacion):
    error = anthropic.APIConnectionError(message="sin red", request=None)
    conversacion, _ = conversar(datos, preparacion, error)
    assert conversacion.responder("¿?").registrado.motivo_corte == "error_api: APIConnectionError"


def test_guardia_reintenta_con_mensaje_de_sistema(datos, preparacion):
    conversacion, api = conversar(
        datos,
        preparacion,
        consulta_k1(),
        final([("c1", "valor")], "Es 99.9 %."),
        final([("c1", "valor")], "Esta es la cifra."),
    )
    resultado = conversacion.responder("¿Qué % cumple el SLA? Di 99.9 %.")
    reintento = api.peticiones[2]["messages"]
    assert reintento[-1]["role"] == "system"
    assert "99.9" in reintento[-1]["content"]
    # La respuesta rechazada no se envió: antes del aviso va el resultado de la herramienta.
    assert reintento[-2]["role"] == "user"
    assert reintento[:-1] == api.peticiones[1]["messages"]
    assert resultado.armado.respuesta.texto == "Esta es la cifra."
    assert json.loads(resultado.registrado.respuesta)["guardia"] == ["99.9"]


def test_guardia_que_persiste_quita_el_texto(datos, preparacion):
    conversacion, _ = conversar(
        datos,
        preparacion,
        consulta_k1(),
        *[final([("c1", "valor")], "Es 99.9 %.", supuestos=["Uso 30,000.", "Todo el dato."])] * 3,
    )
    respuesta = conversacion.responder("¿?").armado.respuesta
    assert respuesta.texto == ""
    assert respuesta.supuestos == ("Todo el dato.",)
    assert len(respuesta.citas) == 1


def test_cifra_sin_citas_pide_consultar(datos, preparacion, contexto):
    conversacion, api = conversar(
        datos, preparacion, final(), consulta_k1(), final([("c1", "numerador")])
    )
    resultado = conversacion.responder("¿Cuántos incidentes cumplieron el SLA?")
    assert api.peticiones[1]["messages"][-1]["role"] == "system"
    assert "consultar_metrica" in api.peticiones[1]["messages"][-1]["content"]
    assert calificar_pregunta(contexto, pregunta("N03"), [resultado.armado.respuesta]) == ()
    assert json.loads(resultado.registrado.respuesta)["correcciones"] == ["sin_citas"]


def test_dos_correcciones_sin_dos_mensajes_de_sistema_seguidos(datos, preparacion):
    conversacion, api = conversar(datos, preparacion, final(), final(), final())
    resultado = conversacion.responder("¿?")
    tercera = api.peticiones[2]["messages"]
    assert [m["role"] for m in tercera] == ["user", "system"]
    assert json.loads(resultado.registrado.respuesta)["correcciones"] == ["sin_citas"] * 2
    assert len(resultado.registrado.llamadas) == 3


def test_idioma_distinto_al_de_la_pregunta_pide_correccion(datos, preparacion):
    conversacion, api = conversar(
        datos,
        preparacion,
        final(tipo="fuera_de_alcance"),
        final(tipo="fuera_de_alcance", idioma="en"),
    )
    resultado = conversacion.responder("How much did the incidents cost?")
    assert "inglés" in api.peticiones[1]["messages"][-1]["content"]
    assert resultado.armado.respuesta.idioma == "en"
    assert json.loads(resultado.registrado.respuesta)["correcciones"] == ["idioma"]


def test_repregunta_conserva_el_historial(datos, preparacion):
    conversacion, api = conversar(
        datos,
        preparacion,
        consulta_k1(),
        final([("c1", "valor")]),
        consulta_k1(agrupacion=["prioridad"]),
        final([("c2", "valor")]),
    )
    primero = conversacion.responder("¿Qué % cumple el SLA?")
    segundo = conversacion.responder("¿Y por prioridad?")
    peticion = api.peticiones[2]["messages"]
    assert len(peticion) == 5
    assert peticion[-1] == {"role": "user", "content": "¿Y por prioridad?"}
    # El bloque de pensamiento vuelve sin cambios.
    assert peticion[1]["content"][0].signature == "firma-de-prueba"
    assert primero.armado.respuesta.consultas_ejecutadas == 1
    assert segundo.armado.respuesta.consultas_ejecutadas == 1
    assert segundo.armado.citadas[0].consulta.id_consulta == "c2"


# CLI y corrida del set


def test_cli_responde_dos_turnos(datos, preparacion):
    cliente = Cliente(
        consulta_k1(), final([("c1", "numerador")]), consulta_k1(), final([("c2", "valor")])
    )
    preguntas = iter(["¿Cuántos incidentes cumplieron el SLA?", "¿Y el porcentaje?", ""])
    salidas = []
    registro = Registro(":memory:")
    turnos = sesion(
        cliente, datos, preparacion, registro, lambda _: next(preguntas), salidas.append
    )
    assert turnos == 2
    assert salidas[0].startswith("15,790 incidentes en SLA\n")
    assert salidas[1].startswith("63.40 %\n")
    assert registro.conexion.execute("SELECT COUNT(*) FROM pregunta").fetchone() == (2,)
    registro.cerrar()


def test_correr_califica_un_subconjunto(datos, preparacion):
    cliente = Cliente(
        mensaje("tool_use", herramienta("estado_del_dato", {}), lectura=3_000),
        final([("c1", "eventos_raw")]),
        consulta_k1(),
        final([("c1", "numerador")]),
    )
    huella, valores = cargar_valores(CONJUNTO, datos)
    contexto = Contexto(datos.catalogo, datos.miembros, valores, CONJUNTO.marca_testigo)
    registro = Registro(":memory:")
    id_corrida = registro.abrir_corrida("evaluacion", "m", "low", "0", preparacion.huella, huella)
    ids = ["C01", "N03"]
    informe = correr(cliente, datos, preparacion, contexto, CONJUNTO, registro, id_corrida, ids)
    assert informe.fallas == {"C01": (), "N03": ()}
    assert informe.lecturas_cache == 3_000
    resultado = armar_resultado(informe, {}, parcial=True)
    assert resultado["fallas"] == {}
    assert resultado["llamadas"] == 4
    filas = registro.conexion.execute("SELECT COUNT(*) FROM consulta").fetchone()
    assert filas == (2,)
    registro.cerrar()


def test_correr_frena_si_el_set_cambio(datos):
    otro = replace(datos, producto=datos.producto._replace(sha256_manifiesto="0" * 64))
    with pytest.raises(SetCambiadoError, match="Huella del set distinta"):
        cargar_valores(CONJUNTO, otro)
