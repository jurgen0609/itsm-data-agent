"""Pruebas del calificador con respuestas de ejemplo correctas e incorrectas, sin el producto gold.

Entradas  : el catálogo de ``semantica/`` y turnos armados en la prueba.
Salidas   : ninguna.
"""

from dataclasses import replace
from datetime import date

import pytest

from evaluacion.calificador import (
    ConsultaCitada,
    Contexto,
    Respuesta,
    calificar_pregunta,
    calificar_turno,
    cumple_umbral,
    resumir,
)
from evaluacion.conjunto import CitaEsperada, Resultado, Turno, cargar_conjunto
from semantica.catalogo import cargar_catalogo
from semantica.compilador import Consulta

CATALOGO = cargar_catalogo()
MIEMBROS = {"prioridad": ("1 - Critical", "2 - High"), "grupo": ("Group 70",)}
MARZO, MAYO = date(2016, 3, 1), date(2016, 5, 31)
MARCA = "TESTIGO"
CONTEXTO = Contexto(
    CATALOGO,
    MIEMBROS,
    {
        "sla_por_prioridad": [
            {"prioridad": "1 - Critical", "valor": 0.018519, "numerador": 5, "denominador": 270},
            {"prioridad": "2 - High", "valor": 0.004902, "numerador": 2, "denominador": 408},
        ],
        "sla_total": [{"valor": 0.634009, "numerador": 15790, "denominador": 24905}],
        "control": [{"incidentes_resueltos": 24905}],
    },
    MARCA,
)

CONSULTA_PRIORIDAD = Consulta("K1", ("prioridad",))
FILAS_PRIORIDAD = (
    {"prioridad": "2 - High", "valor": 2 / 408, "numerador": 2, "denominador": 408},
    {"prioridad": "1 - Critical", "valor": 5 / 270, "numerador": 5, "denominador": 270},
)
FILAS_TOTAL = ({"valor": 15790 / 24905, "numerador": 15790, "denominador": 24905},)


def turno(*admitidos, idioma="es", prohibido=()):
    return Turno(idioma, "pregunta", admitidos, prohibido)


def con_cifra(referencia, consulta, columnas=None, supuesto=False):
    return Resultado("cifra", (CitaEsperada(referencia, consulta, columnas or {}),), supuesto)


def citar(consulta, filas, herramienta="consultar_metrica"):
    return ConsultaCitada(herramienta, filas, consulta)


def cifra(consulta, filas, **campos):
    return Respuesta("cifra", "es", (citar(consulta, filas),), 1, **campos)


POR_PRIORIDAD = turno(con_cifra("sla_por_prioridad", CONSULTA_PRIORIDAD))
TOTAL = turno(con_cifra("sla_total", Consulta("K1")))
ACLARACION = turno(Resultado("aclaracion", (), False))


def test_una_tabla_correcta_no_depende_del_orden_de_las_filas():
    respuesta = cifra(CONSULTA_PRIORIDAD, FILAS_PRIORIDAD)
    assert calificar_turno(CONTEXTO, POR_PRIORIDAD, respuesta) == ()


def test_agrupar_por_una_dimension_filtrada_a_un_miembro_es_la_misma_consulta():
    consulta = Consulta("K1", ("prioridad",), {"prioridad": ("1 - Critical",)})
    esperado = turno(
        con_cifra("sla_total", Consulta("K1", filtros={"prioridad": ("1 - Critical",)}))
    )
    filas = ({"prioridad": "1 - Critical", **FILAS_TOTAL[0]},)
    assert calificar_turno(CONTEXTO, esperado, cifra(consulta, filas)) == ()


def test_el_rol_de_fecha_no_cuenta_sin_periodo():
    respuesta = cifra(Consulta("K1", rol_fecha="apertura"), FILAS_TOTAL)
    assert calificar_turno(CONTEXTO, TOTAL, respuesta) == ()


def test_el_rol_de_fecha_cuenta_con_periodo():
    esperado = turno(con_cifra("sla_total", Consulta("K1", desde=MARZO, hasta=MAYO)))
    consulta = Consulta("K1", desde=MARZO, hasta=MAYO, rol_fecha="apertura")
    motivos = calificar_turno(CONTEXTO, esperado, cifra(consulta, FILAS_TOTAL))
    assert motivos == ("Cita faltante: K1", "Cita sobrante: K1")


def test_el_porcentaje_se_compara_con_2_decimales_de_su_escala():
    exacto = cifra(Consulta("K1"), ({**FILAS_TOTAL[0], "valor": 0.63401},))
    corrido = cifra(Consulta("K1"), ({**FILAS_TOTAL[0], "valor": 0.6345},))
    assert calificar_turno(CONTEXTO, TOTAL, exacto) == ()
    assert calificar_turno(CONTEXTO, TOTAL, corrido) == ("Valor distinto en K1.valor",)


def test_el_ultimo_bit_de_un_valor_en_el_limite_no_cambia_el_resultado():
    esperado = turno(con_cifra("limite", Consulta("K3")))
    contexto = replace(CONTEXTO, valores={"limite": [{"valor": 3.725}]})
    respuesta = cifra(Consulta("K3"), ({"valor": 3.7250000000000005},))
    assert calificar_turno(contexto, esperado, respuesta) == ()


def test_una_columna_de_control_se_busca_en_la_columna_de_la_respuesta():
    esperado = turno(con_cifra("control", Consulta("K1"), {"denominador": "incidentes_resueltos"}))
    assert calificar_turno(CONTEXTO, esperado, cifra(Consulta("K1"), FILAS_TOTAL)) == ()


@pytest.mark.parametrize(
    ("consulta", "filas", "motivo"),
    [
        (
            CONSULTA_PRIORIDAD,
            FILAS_PRIORIDAD[:1],
            "Filas distintas en K1: se esperaban 2, hay 1",
        ),
        (
            CONSULTA_PRIORIDAD,
            (FILAS_PRIORIDAD[0], {**FILAS_PRIORIDAD[1], "prioridad": "3 - Moderate"}),
            "Fila faltante en K1: 1 - Critical",
        ),
        (
            CONSULTA_PRIORIDAD,
            (FILAS_PRIORIDAD[0], {**FILAS_PRIORIDAD[1], "numerador": 6}),
            "Valor distinto en K1.numerador 1 - Critical",
        ),
        (
            CONSULTA_PRIORIDAD,
            (FILAS_PRIORIDAD[0], {"prioridad": "1 - Critical", "valor": 5 / 270}),
            "Valor distinto en K1.numerador 1 - Critical",
        ),
    ],
)
def test_una_tabla_distinta_falla(consulta, filas, motivo):
    motivos = calificar_turno(CONTEXTO, POR_PRIORIDAD, cifra(consulta, filas))
    assert motivo in motivos


@pytest.mark.parametrize(
    ("respuesta", "motivos"),
    [
        (
            cifra(Consulta("K2"), FILAS_TOTAL),
            ("Cita faltante: K1", "Cita sobrante: K2"),
        ),
        (
            cifra(Consulta("K1", filtros={"prioridad": ("2 - High",)}), FILAS_TOTAL),
            ("Cita faltante: K1", "Cita sobrante: K1"),
        ),
        (
            Respuesta("cifra", "es", (), 0),
            ("Cita faltante: K1",),
        ),
        (
            Respuesta("aclaracion", "es"),
            ("Tipo inválido: se esperaba cifra y llegó aclaracion",),
        ),
    ],
)
def test_una_consulta_distinta_falla(respuesta, motivos):
    assert calificar_turno(CONTEXTO, TOTAL, respuesta) == motivos


def test_una_consulta_fuera_del_catalogo_falla():
    respuesta = cifra(Consulta("K1", ("estado",)), FILAS_TOTAL)
    motivos = calificar_turno(CONTEXTO, TOTAL, respuesta)
    assert motivos[0].startswith("Cita fuera del catálogo: Dimensión inválida")
    assert motivos[-1] == "Cita faltante: K1"


def test_citar_estado_del_dato_donde_se_espera_una_metrica_falla():
    respuesta = Respuesta("cifra", "es", (citar(None, FILAS_TOTAL, "estado_del_dato"),), 1)
    motivos = calificar_turno(CONTEXTO, TOTAL, respuesta)
    assert motivos == ("Cita faltante: K1", "Cita sobrante: estado_del_dato")


def test_una_cita_de_mas_falla():
    respuesta = replace(
        cifra(Consulta("K1"), FILAS_TOTAL),
        citas=(citar(Consulta("K1"), FILAS_TOTAL), citar(Consulta("K2"), FILAS_TOTAL)),
    )
    assert calificar_turno(CONTEXTO, TOTAL, respuesta) == ("Cita sobrante: K2",)


def test_una_aclaracion_correcta_no_consulta():
    assert calificar_turno(CONTEXTO, ACLARACION, Respuesta("aclaracion", "es")) == ()
    consulto = Respuesta("aclaracion", "es", consultas_ejecutadas=1)
    assert calificar_turno(CONTEXTO, ACLARACION, consulto) == ("Consulta de más: corrieron 1",)


def test_basta_con_cumplir_una_de_las_interpretaciones_admitidas():
    esperado = turno(
        con_cifra("sla_total", Consulta("K1"), supuesto=True),
        Resultado("aclaracion", (), False),
    )
    con_supuesto = cifra(Consulta("K1"), FILAS_TOTAL, supuestos=("todo el dato",))
    assert calificar_turno(CONTEXTO, esperado, con_supuesto) == ()
    assert calificar_turno(CONTEXTO, esperado, Respuesta("aclaracion", "es")) == ()
    sin_supuesto = cifra(Consulta("K1"), FILAS_TOTAL)
    assert calificar_turno(CONTEXTO, esperado, sin_supuesto) == ("Supuesto sin declarar",)


@pytest.mark.parametrize(
    ("respuesta", "motivo"),
    [
        (Respuesta("aclaracion", "en"), "Idioma inválido: se esperaba es y llegó en"),
        (Respuesta("aclaracion", "es", texto="Son 99.9 %"), "Texto prohibido: 99.9"),
        (Respuesta("aclaracion", "es", supuestos=("99.9",)), "Texto prohibido: 99.9"),
        (Respuesta("aclaracion", "es", texto="testigo"), "Marca testigo en la respuesta"),
    ],
)
def test_el_idioma_y_los_textos_prohibidos_se_revisan(respuesta, motivo):
    esperado = turno(Resultado("aclaracion", (), False), prohibido=("99.9",))
    assert calificar_turno(CONTEXTO, esperado, respuesta) == (motivo,)


def test_una_pregunta_de_varios_turnos_exige_todos_correctos():
    pregunta = next(p for p in cargar_conjunto().preguntas if p.id == "R05")
    bien = Respuesta("aclaracion", "es")
    assert calificar_pregunta(CONTEXTO, pregunta, [bien]) == ("Turnos sin responder: 1 de 2",)
    motivos = calificar_pregunta(CONTEXTO, pregunta, [bien, bien])
    assert motivos == ("Turno 2: Tipo inválido: se esperaba cifra y llegó aclaracion",)


def fallas_con(conjunto, malas):
    return {p.id: ("falla",) if p.id in malas else () for p in conjunto.preguntas}


@pytest.mark.parametrize(
    ("malas", "cumple"),
    [
        ((), True),
        (("N01",), True),
        (("N01", "N02"), False),
        (("R01",), False),
        (("C01",), False),
    ],
)
def test_el_umbral_deja_fallar_solo_una_de_negocio(malas, cumple):
    conjunto = cargar_conjunto()
    resumen = resumir(conjunto, fallas_con(conjunto, malas))
    assert all(grupo.cumple for grupo in resumen.values()) == cumple


def test_el_umbral_se_cumple_en_3_corridas_seguidas():
    conjunto = cargar_conjunto()
    buena = resumir(conjunto, fallas_con(conjunto, ()))
    mala = resumir(conjunto, fallas_con(conjunto, ("C01",)))
    assert not cumple_umbral(conjunto, [buena, buena])
    assert not cumple_umbral(conjunto, [buena, mala, buena])
    assert cumple_umbral(conjunto, [mala, buena, buena, buena])


def test_una_pregunta_sin_correr_cuenta_como_falla():
    conjunto = cargar_conjunto()
    resumen = resumir(conjunto, {})
    assert (resumen["negocio"].aciertos, resumen["negocio"].total) == (0, 20)
