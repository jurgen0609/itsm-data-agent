"""Pruebas de la elección de las corridas que se graban para la regresión.

Entradas  : informes armados en una carpeta temporal.
Salidas   : ninguna.
"""

import json

from herramientas.grabar_regresion import leer_racha


def escribir_informe(carpeta, numero, huella_prompt="p"):
    informe = {
        "corrida": f"c{numero}",
        "fecha": f"2026-12-{numero:02d}",
        "huella_set": "s",
        "huella_prompt": huella_prompt,
    }
    (carpeta / f"evaluacion-{numero}.json").write_text(json.dumps(informe), encoding="utf-8")


def test_graba_las_3_ultimas_con_registro_en_ctrl(tmp_path):
    escribir_informe(tmp_path, 1, huella_prompt="anterior")
    for numero in (2, 3, 4, 5):
        escribir_informe(tmp_path, numero)
    # La corrida 5 es de GitHub: tiene informe y no tiene registro local.
    racha = leer_racha({"c1", "c2", "c3", "c4"}, tmp_path)
    assert [informe["corrida"] for informe in racha] == ["c2", "c3", "c4"]


def test_sin_informes_no_hay_racha(tmp_path):
    assert leer_racha(set(), tmp_path) == []
