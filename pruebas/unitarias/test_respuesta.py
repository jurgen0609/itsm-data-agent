"""Pruebas de la respuesta final: esquema, armado, guardia de números y formato E1.

Entradas  : el catálogo de ``semantica/`` y consultas armadas a mano, sin el producto gold.
Salidas   : ninguna.
"""

import json
from datetime import date

import pytest

from agente.herramientas import ConsultaHecha
from agente.presentacion import (
    formatear_fecha,
    formatear_numero,
    formatear_porcentaje,
    presentar,
)
from agente.respuesta import (
    TIPO_SIN_RESPUESTA,
    Citada,
    SalidaInvalidaError,
    armar,
    definir_formato,
    detectar_idioma,
    leer_salida,
    limpiar_salida,
    mensaje_reintento,
    numeros_admitidos,
    resolver_citas,
    revisar_salida,
    sin_respuesta,
)
from evaluacion.conjunto import CONSULTAR_METRICA, ESTADO_DEL_DATO, cargar_conjunto
from semantica.catalogo import cargar_catalogo
from semantica.compilador import Consulta, SqlCompilado

CATALOGO = cargar_catalogo()
FECHAS_DEL_DATO = (date(2016, 2, 29), CATALOGO.fin_del_dato)
FILA_K1 = {"valor": 0.6340092350933547, "numerador": 15790, "denominador": 24905}


def compilado(**cambios):
    base = {
        "sql": "SELECT 1;",
        "parametros": (),
        "agrupacion": (),
        "filtros": (),
        "rol_fecha": "resolucion",
        "desde": None,
        "hasta": None,
        "fecha_corte": None,
        "advertencias": ("meta_sla", "concentracion"),
        "pagina": "p2",
    }
    return SqlCompilado(**{**base, **cambios})


def consulta_k1(identificador="c1", **cambios):
    return ConsultaHecha(
        identificador, CONSULTAR_METRICA, Consulta("K1"), compilado(**cambios), (FILA_K1,), 1
    )


def salida(**cambios):
    base = {"tipo": "cifra", "idioma": "es", "citas": [], "supuestos": [], "texto": ""}
    return {**base, **cambios}


# Esquema y lectura


def test_formato_es_estricto():
    esquema = definir_formato(CATALOGO)["schema"]
    cita = esquema["properties"]["citas"]["items"]
    assert esquema["additionalProperties"] is False
    assert set(esquema["required"]) == set(esquema["properties"])
    assert cita["additionalProperties"] is False
    destacables = cita["properties"]["destacar"]["enum"]
    assert {"valor", "numerador", "denominador", "p90", "eventos_raw"} <= set(destacables)
    # El idioma va primero, para que el modelo lo fije antes de escribir.
    assert next(iter(esquema["properties"])) == "idioma"


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [("no es json", "Salida que no es JSON"), ('{"tipo": "cifra"}', "Salida sin")],
)
def test_leer_salida_invalida(texto, mensaje):
    with pytest.raises(SalidaInvalidaError, match=mensaje):
        leer_salida(texto)


def test_leer_salida_valida():
    assert leer_salida(json.dumps(salida()))["tipo"] == "cifra"


# Armado


def test_resolver_citas_descarta_y_no_repite():
    consultas = {"c1": consulta_k1()}
    citas = [
        {"id_consulta": "c1", "destacar": "numerador"},
        {"id_consulta": "c1", "destacar": "valor"},
        {"id_consulta": "c9", "destacar": "valor"},
    ]
    citadas, descartadas = resolver_citas(citas, consultas)
    assert [c.destacar for c in citadas] == ["numerador"]
    assert descartadas == ("c9",)


def test_destacar_que_la_consulta_no_trae_usa_valor():
    citadas, _ = resolver_citas([{"id_consulta": "c1", "destacar": "p90"}], {"c1": consulta_k1()})
    assert citadas[0].destacar == "valor"


def test_armar_da_la_respuesta_del_calificador():
    citas = [{"id_consulta": "c1", "destacar": "numerador"}]
    armado = armar(salida(citas=citas, supuestos=["s"]), {"c1": consulta_k1()}, 1)
    respuesta = armado.respuesta
    assert respuesta.tipo == "cifra"
    assert respuesta.consultas_ejecutadas == 1
    assert respuesta.citas[0].herramienta == CONSULTAR_METRICA
    assert respuesta.citas[0].filas == (FILA_K1,)
    assert respuesta.supuestos == ("s",)


def test_sin_respuesta():
    armado = sin_respuesta("en", 2, "No answer.")
    assert armado.respuesta.tipo == TIPO_SIN_RESPUESTA
    assert armado.respuesta.consultas_ejecutadas == 2


# Guardia


@pytest.fixture
def admitidos():
    citada = Citada(consulta_k1(desde=date(2017, 1, 1), hasta=date(2017, 1, 31)), "valor")
    return numeros_admitidos(CATALOGO, [citada], FECHAS_DEL_DATO)


@pytest.mark.parametrize(
    "texto",
    [
        "El 63.40 % cumple el SLA.",
        "Son 15,790 de 24,905.",
        "Cerca del 63 %.",
        "Del 1 de enero de 2017 al 2017-01-31.",
        "El dato llega al 18 de febrero de 2017.",
        "El 98.1 % se abre en 2016.",
        "La métrica K1 y su p90.",
    ],
)
def test_guardia_admite(texto, admitidos):
    assert revisar_salida(salida(texto=texto), admitidos) == []


@pytest.mark.parametrize(
    ("texto", "suelto"),
    [
        ("Es 99.9 %.", "99.9"),
        ("Es 99,9 %.", "99,9"),
        ("Hay 30,000 incidentes.", "30,000"),
        ("Hay 30.000 incidentes.", "30.000"),
        ("Son 15,791.", "15,791"),
    ],
)
def test_guardia_rechaza(texto, suelto, admitidos):
    assert revisar_salida(salida(texto=texto), admitidos) == [suelto]


def test_guardia_revisa_supuestos_y_limpia(admitidos):
    mala = salida(texto="Es 99.9 %.", supuestos=["Uso 2017.", "Uso 30000."])
    assert revisar_salida(mala, admitidos) == ["99.9", "30000"]
    limpia = limpiar_salida(mala, admitidos)
    assert limpia["texto"] == ""
    assert limpia["supuestos"] == ["Uso 2017."]
    assert "99.9" in mensaje_reintento(["99.9"])


def test_guardia_admite_miembros_filtrados():
    hecha = consulta_k1(filtros=(("grupo", ("Group 70",)),))
    admitidos = numeros_admitidos(CATALOGO, [Citada(hecha, "valor")], FECHAS_DEL_DATO)
    assert revisar_salida(salida(texto="En el grupo 70."), admitidos) == []


# Idioma de la pregunta


def test_detectar_idioma_en_todo_el_set():
    turnos = [t for p in cargar_conjunto().preguntas for t in p.turnos]
    distintos = [t.pregunta for t in turnos if detectar_idioma(t.pregunta) != t.idioma]
    assert distintos == []


@pytest.mark.parametrize(
    ("pregunta", "idioma"),
    [
        ("How many incidents does the group \"Group 70' OR '1'='1\" have?", "en"),
        ("Solo la crítica", "es"),
        ("K1", None),
    ],
)
def test_detectar_idioma(pregunta, idioma):
    assert detectar_idioma(pregunta) == idioma


# Formato E1


def test_formato_e1():
    assert formatear_numero(24905) == "24,905"
    assert formatear_numero(16.08) == "16.08"
    assert formatear_porcentaje(0.634009, "es") == "63.40 %"
    assert formatear_porcentaje(0.634009, "en") == "63.40%"
    assert formatear_fecha(date(2017, 2, 18), "es") == "18 de febrero de 2017"
    assert formatear_fecha(date(2016, 9, 1), "es") == "1 de setiembre de 2016"
    assert formatear_fecha(date(2017, 2, 18), "en") == "February 18, 2017"


def test_presentar_k1_muestra_numerador_y_denominador():
    citas = [{"id_consulta": "c1", "destacar": "numerador"}]
    armado = armar(salida(citas=citas, texto="Esta es la cifra."), {"c1": consulta_k1()}, 1)
    texto = presentar(CATALOGO, armado)
    assert texto.startswith("Esta es la cifra.\n\n15,790 incidentes en SLA\n")
    assert (
        "15,790 incidentes en SLA de 24,905 incidentes con fecha de resolución (63.40 %)" in texto
    )
    assert "Período: todo el dato, hasta el 18 de febrero de 2017." in texto
    assert "pageName=p2" in texto


def test_presentar_en_ingles_con_tabla_truncada():
    filas = tuple({"grupo": f"Group {n}", **FILA_K1} for n in range(2))
    hecha = ConsultaHecha(
        "c1",
        CONSULTAR_METRICA,
        Consulta("K1", ("grupo",)),
        compilado(agrupacion=("grupo",)),
        filas,
        71,
    )
    armado = armar(
        salida(idioma="en", citas=[{"id_consulta": "c1", "destacar": "valor"}]), {"c1": hecha}, 1
    )
    texto = presentar(CATALOGO, armado)
    assert "Group 0 | 63.40% | 15,790 | 24,905" in texto
    assert "Showing 2 of 71 rows." in texto
    assert "Period: all the data, up to February 18, 2017." in texto


def test_presentar_cifra_del_dato():
    fila = {"eventos_raw": 141712, "incidentes": 24918}
    hecha = ConsultaHecha("c1", ESTADO_DEL_DATO, None, compilado(pagina=None), (fila,), 1)
    citas = [{"id_consulta": "c1", "destacar": "eventos_raw"}]
    texto = presentar(CATALOGO, armar(salida(citas=citas), {"c1": hecha}, 1))
    assert texto.startswith("Eventos en RAW: 141,712\n")
    assert "app.powerbi.com" not in texto
