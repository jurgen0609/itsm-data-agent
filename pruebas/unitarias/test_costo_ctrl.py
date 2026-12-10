"""Pruebas del costo de una llamada y del registro en ``ctrl``.

Entradas  : precios de prueba y una base DuckDB en memoria.
Salidas   : ninguna.
"""

import json
from types import SimpleNamespace

import pytest

from agente.configuracion import Precio
from agente.costo import Tokens, calcular_costo, leer_tokens
from agente.ctrl import Intento, Llamada, Registro, TurnoRegistrado

PRECIO = Precio("2026-12-10", 100_000, 0.10, 0.50, 0.50, 2.50, 1.25, 0.1)


def test_leer_tokens_con_nulos():
    usage = SimpleNamespace(input_tokens=10, output_tokens=5, cache_creation_input_tokens=None)
    assert leer_tokens(usage) == Tokens(10, 5, 0, 0)


def test_costo_con_tarifa_corta():
    # 1,000 sin caché a 0.10, 4,000 escritos a 0.125, 20,000 leídos a 0.01 y 500 de salida a 0.50.
    tokens = Tokens(entrada=1_000, salida=500, escritura_cache=4_000, lectura_cache=20_000)
    esperado = (1_000 * 0.10 + 4_000 * 0.125 + 20_000 * 0.01 + 500 * 0.50) / 1_000_000
    assert calcular_costo(tokens, PRECIO) == pytest.approx(esperado)
    assert calcular_costo(tokens, PRECIO) == pytest.approx(0.00105)


def test_costo_con_tarifa_larga():
    tokens = Tokens(entrada=90_000, salida=1_000, escritura_cache=0, lectura_cache=20_000)
    esperado = (90_000 * 0.50 + 20_000 * 0.05 + 1_000 * 2.50) / 1_000_000
    assert calcular_costo(tokens, PRECIO) == pytest.approx(esperado)


def test_registro_en_memoria():
    registro = Registro(":memory:")
    id_corrida = registro.abrir_corrida(
        "evaluacion", "claude-haiku-5-5", "low", "2.14.0", "h1", "s1"
    )
    llamada = Llamada(
        "req_1", "end_turn", 10, 5, 0, 4_000, 0.001, 12.5, ("consultar_metrica",), "{}"
    )
    intento = Intento("consultar_metrica", "{}", "c1", "K1", "SELECT 1;", "[]", 1, 1, 3.0, None)
    turno = TurnoRegistrado("¿?", "es", "cifra", 0.001, 20.0, None, "{}", (llamada,), (intento,))
    registro.registrar_turno(id_corrida, "N03", 1, turno, ())
    registro.cerrar_corrida(id_corrida, 0.001, json.dumps({"negocio": [1, 1]}))
    conexion = registro.conexion
    assert conexion.execute("SELECT Llamadas, Motivos FROM pregunta").fetchone() == (1, "[]")
    lectura = conexion.execute("SELECT TokensLecturaCache, Herramientas FROM llamada").fetchone()
    assert lectura == (4_000, '["consultar_metrica"]')
    assert conexion.execute("SELECT IdConsulta, Metrica FROM consulta").fetchone() == ("c1", "K1")
    assert conexion.execute("SELECT CostoUsd FROM corrida").fetchone() == (0.001,)
    registro.cerrar()
