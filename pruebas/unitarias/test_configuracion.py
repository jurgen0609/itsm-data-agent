"""Pruebas de la lectura de la configuración del agente, los precios y la clave.

Entradas  : ``config/agente.toml``, ``config/precios.toml`` y archivos ``.env`` de prueba.
Salidas   : ninguna; no leen el ``.env`` real.
"""

import os

import pytest

from agente.configuracion import (
    VARIABLE_CLAVE,
    ConfiguracionInvalidaError,
    cargar_clave,
    leer_configuracion,
    leer_precio,
)


def test_la_configuracion_fija_haiku_en_low_con_los_topes_de_la_spec():
    configuracion = leer_configuracion()
    assert (configuracion.modelo, configuracion.esfuerzo) == ("claude-haiku-5-5", "low")
    topes = configuracion.topes
    assert topes.llamadas_por_pregunta == 6
    assert topes.max_tokens == 4096
    assert topes.costo_por_pregunta_usd == pytest.approx(0.02)
    assert topes.costo_por_corrida_usd == pytest.approx(2.0)
    assert topes.filas_por_consulta == 50


def test_el_modelo_configurado_tiene_precio_con_fecha():
    precio = leer_precio(leer_configuracion().modelo)
    assert precio.fecha == "2026-12-10"
    assert (precio.entrada_usd_por_millon, precio.salida_usd_por_millon) == (0.10, 0.50)
    assert precio.factor_lectura_cache == pytest.approx(0.1)


def test_un_modelo_sin_precio_falla_con_mensaje():
    with pytest.raises(ConfiguracionInvalidaError, match="Modelo sin precio"):
        leer_precio("claude-otro")


def test_la_clave_sale_del_env_sin_pisar_el_entorno(tmp_path, monkeypatch):
    monkeypatch.delenv(VARIABLE_CLAVE, raising=False)
    archivo = tmp_path / ".env"
    archivo.write_text(f"{VARIABLE_CLAVE}=clave-de-prueba\n", encoding="utf-8")
    cargar_clave(archivo)
    valor = os.environ[VARIABLE_CLAVE]
    # monkeypatch la registra para quitarla al terminar la prueba.
    monkeypatch.setenv(VARIABLE_CLAVE, valor)
    assert valor == "clave-de-prueba"


def test_sin_clave_falla_sin_mostrar_valores(tmp_path, monkeypatch):
    monkeypatch.delenv(VARIABLE_CLAVE, raising=False)
    with pytest.raises(ConfiguracionInvalidaError, match=f"Falta {VARIABLE_CLAVE}"):
        cargar_clave(tmp_path / ".env")
