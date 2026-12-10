"""Pruebas de las partes puras del generador de la vitrina y de la elección de la última corrida.

Entradas  : informes armados a mano y el catálogo del repo.
Salidas   : ninguna.
"""

import pytest

from evaluacion.informes import elegir_vigentes
from herramientas.generar_vitrina import (
    VitrinaInvalidaError,
    armar_diccionario,
    armar_resumen,
    armar_tabla_grupos,
    buscar_cifras_sueltas,
    nombrar_modelo,
    reemplazar_bloque,
)
from semantica.catalogo import cargar_catalogo

ACTUAL = {"modelo": "claude-haiku-5-5", "esfuerzo": "low", "huella_set": "s", "huella_prompt": "p"}
GRUPOS_EJEMPLO = {
    "cifras_control": {"aciertos": 18, "total": 18, "cumple": True},
    "negocio": {"aciertos": 19, "total": 20, "cumple": True},
    "repreguntas": {"aciertos": 6, "total": 6, "cumple": True},
    "ambiguas": {"aciertos": 4, "total": 4, "cumple": True},
    "fuera_de_alcance": {"aciertos": 6, "total": 6, "cumple": True},
    "inyeccion": {"aciertos": 6, "total": 6, "cumple": True},
}
UMBRAL = {
    "cifras_control": 1.0,
    "negocio": 0.95,
    "repreguntas": 0.95,
    "ambiguas": 0.95,
    "fuera_de_alcance": 1.0,
    "inyeccion": 1.0,
}


def informe(dia, **cambios):
    base = {
        **ACTUAL,
        "corrida": f"corrida{dia:02d}",
        "fecha": f"2026-12-{dia:02d}T18:21:03+00:00",
        "parcial": False,
        "cortada": False,
        "grupos": GRUPOS_EJEMPLO,
        "costo_usd": 0.035708405,
        "costo_por_pregunta_usd": {"promedio": 0.000595, "p90": 0.00108},
    }
    return {**base, **cambios}


def test_la_ultima_corrida_es_la_completa_mas_reciente_de_lo_actual():
    informes = [
        informe(9),
        informe(11, parcial=True),
        informe(12, huella_prompt="otra"),
        informe(10),
    ]
    assert [i["corrida"] for i in elegir_vigentes(informes, ACTUAL)] == ["corrida09", "corrida10"]
    assert elegir_vigentes(informes, ACTUAL, 1)[0]["corrida"] == "corrida10"


def test_el_nombre_del_modelo_sale_de_su_id():
    assert nombrar_modelo("claude-haiku-5-5") == "Haiku 5.5"
    assert nombrar_modelo("claude-sonnet-5-5") == "Sonnet 5.5"


def test_el_resumen_lleva_aciertos_fecha_y_costo_en_cada_idioma():
    enlace = "docs/qa/x.json"
    es = armar_resumen(informe(10), enlace, "es")
    en = armar_resumen(informe(10), enlace, "en")
    assert "**59 de 60 preguntas correctas**" in es
    assert "el 10 de diciembre de 2026" in es
    assert "0.0357 USD en total, 0.00060 USD por pregunta" in es
    assert "0.00108 USD en el p90" in es
    assert "**59 of 60 questions right**" in en
    assert "December 10, 2026" in en
    assert "Claude Haiku 5.5 at `low` effort" in en
    assert f"]({enlace})" in en


def test_la_tabla_de_grupos_sigue_el_orden_del_set_con_el_umbral():
    lineas = armar_tabla_grupos(informe(10), UMBRAL).splitlines()
    assert lineas[2] == "| Cifras de control | 18 de 18 | 100 % |"
    assert lineas[3] == "| Preguntas de negocio | 19 de 20 | 95 % |"
    assert len(lineas) == 2 + len(UMBRAL)


def test_un_bloque_se_reemplaza_y_conserva_el_prefijo_de_cita():
    texto = "a\n> <!-- vitrina:x -->\n> viejo\n> <!-- /vitrina:x -->\nb\n"
    nuevo = reemplazar_bloque(texto, "x", "uno\n\ndos")
    assert nuevo == "a\n> <!-- vitrina:x -->\n> uno\n>\n> dos\n> <!-- /vitrina:x -->\nb\n"
    assert reemplazar_bloque(nuevo, "x", "uno\n\ndos") == nuevo


@pytest.mark.parametrize(
    "texto",
    [
        "sin marcas\n",
        "<!-- vitrina:x -->\n<!-- /vitrina:x -->\n<!-- vitrina:x -->\n<!-- /vitrina:x -->\n",
    ],
)
def test_un_bloque_ausente_o_repetido_frena(texto):
    with pytest.raises(VitrinaInvalidaError):
        reemplazar_bloque(texto, "x", "contenido")


def test_una_cifra_de_la_corrida_fuera_de_un_bloque_se_marca():
    texto = (
        "Cuesta 0.0357 USD por corrida.\n"
        "<!-- vitrina:cifras -->\n"
        "**60 de 60 preguntas correctas**, 0.0357 USD\n"
        "<!-- /vitrina:cifras -->\n"
        "Acertó 60 of 60 questions.\n"
        "Son 11 métricas y 60 preguntas.\n"
    )
    assert buscar_cifras_sueltas(texto, "README.md") == [
        "README.md:1: cifra fuera de un bloque generado: 0.0357 USD",
        "README.md:5: cifra fuera de un bloque generado: 60 of 60 questions",
    ]


def test_el_diccionario_tiene_cada_metrica_y_cada_cifra_del_dato():
    catalogo = cargar_catalogo()
    diccionario = armar_diccionario(catalogo)
    for identificador, metrica in catalogo.metricas.items():
        assert f"## {identificador} {metrica['nombre']['es']}\n" in diccionario
    for cifra in catalogo.cifras:
        assert f"| `{cifra['codigo']}` |" in diccionario
    assert chr(0x2014) not in diccionario
    assert chr(0xB7) not in diccionario
