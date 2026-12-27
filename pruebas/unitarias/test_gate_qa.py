"""Pruebas de las revisiones puras del gate y del límite de preguntas de la evaluación.

Entradas  : carpetas temporales y los informes armados a mano.
Salidas   : ninguna.
"""

import pytest

from evaluacion.conjunto import cargar_conjunto
from evaluacion.correr import elegir_preguntas
from herramientas.gate_qa import (
    CAPAS,
    CAPAS_RAPIDO,
    ESTADO_FALLA,
    ESTADO_OK,
    CapaFallidaError,
    ResultadoCapa,
    buscar_lista_negra,
    capas_del_nivel,
    es_go,
    evaluar_informes,
    resumir_pytest,
    revisar_documentacion,
)

CONJUNTO = cargar_conjunto()
ACTUAL = {"modelo": "m", "esfuerzo": "low", "huella_set": "s", "huella_prompt": "p"}


def informe(numero, cumple=True, **cambios):
    base = {
        **ACTUAL,
        "corrida": f"corrida{numero}",
        "fecha": f"2026-12-{numero:02d}T00:00:00+00:00",
        "parcial": False,
        "cortada": False,
        "grupos": {"negocio": {"cumple": cumple}},
        "costo_usd": 0.03,
    }
    return {**base, **cambios}


def test_el_nivel_rapido_es_parte_del_completo():
    assert capas_del_nivel("rapido") == CAPAS_RAPIDO
    assert capas_del_nivel("completo") == CAPAS
    assert set(CAPAS_RAPIDO) < set(CAPAS)


def test_una_capa_con_falla_da_no_go():
    ok = ResultadoCapa("estilo", ESTADO_OK, "")
    falla = ResultadoCapa("unitarias", ESTADO_FALLA, "")
    assert es_go([ok])
    assert not es_go([ok, falla])
    assert not es_go([])


def test_tres_corridas_vigentes_pasan():
    assert "3 corridas" in evaluar_informes([informe(1), informe(2), informe(3)], ACTUAL)


@pytest.mark.parametrize(
    "tercero",
    [
        informe(3, huella_prompt="otra"),
        informe(3, parcial=True),
        informe(3, cumple=False),
        informe(3, cortada=True),
    ],
)
def test_una_corrida_que_no_sirve_frena(tercero):
    with pytest.raises(CapaFallidaError):
        evaluar_informes([informe(1), informe(2), tercero], ACTUAL)


def test_una_falla_posterior_no_la_tapan_las_anteriores():
    informes = [informe(1), informe(2), informe(3), informe(4, cumple=False)]
    with pytest.raises(CapaFallidaError, match="corrida4"):
        evaluar_informes(informes, ACTUAL)


def test_pruebas_saltadas_frenan():
    with pytest.raises(CapaFallidaError):
        resumir_pytest("1 passed, 2 skipped in 0.1s")


def test_documentacion_marca_caracteres_enlaces_y_faltantes(tmp_path):
    (tmp_path / "a.md").write_text(f"uno {chr(0x2014)} dos\n[x](falta.md)\n", encoding="utf-8")
    problemas = revisar_documentacion(tmp_path, ["a.md"])
    assert "a.md:1: raya larga" in problemas
    assert "a.md:2: enlace roto falta.md" in problemas
    assert "Falta docs/spec.md" in problemas


def test_la_lista_negra_no_repite_el_termino(tmp_path):
    (tmp_path / "a.txt").write_text("Cliente Secreto\n", encoding="utf-8")
    assert buscar_lista_negra(["secreto", ""], tmp_path, ["a.txt"]) == ["a.txt:1"]


def test_la_lista_negra_ignora_los_identificadores_de_la_api(tmp_path):
    linea = '"id": "msg_011AbCdSecretoEfGhIjKlMn", "nota": "nada"\n'
    (tmp_path / "a.json").write_text(linea + "secreto\n", encoding="utf-8")
    assert buscar_lista_negra(["secreto"], tmp_path, ["a.json"]) == ["a.json:2"]


def test_el_limite_corre_las_primeras_preguntas():
    total = len(CONJUNTO.preguntas)
    assert elegir_preguntas(CONJUNTO, None, 2) == [p.id for p in CONJUNTO.preguntas[:2]]
    assert elegir_preguntas(CONJUNTO, None, total) is None
    assert elegir_preguntas(CONJUNTO, None, None) is None
    assert elegir_preguntas(CONJUNTO, "C01,N03", None) == ["C01", "N03"]
    for malo in (0, total + 1):
        with pytest.raises(ValueError, match="Límite inválido"):
            elegir_preguntas(CONJUNTO, None, malo)
