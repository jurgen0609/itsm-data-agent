"""Pruebas de la forma del set dorado y de su huella, sin el producto gold.

Entradas  : ``evaluacion/preguntas.yaml`` y los SQL de referencia.
Salidas   : ninguna.
"""

import json
from collections import Counter

import pytest
import yaml

from evaluacion.conjunto import (
    CARPETA_REFERENCIA_SET,
    REFERENCIA_CONTROL,
    RUTA_CONGELADO,
    RUTA_PREGUNTAS,
    ConjuntoInvalidoError,
    calcular_huella,
    cargar_conjunto,
    referencias,
    ruta_referencia,
)
from herramientas.descargar_gold import RUTA_CONFIGURACION, leer_producto

CONJUNTO = cargar_conjunto()


def test_el_set_tiene_60_preguntas_repartidas_como_la_spec():
    assert Counter(pregunta.grupo for pregunta in CONJUNTO.preguntas) == {
        "cifras_control": 18,
        "negocio": 20,
        "repreguntas": 6,
        "ambiguas": 4,
        "fuera_de_alcance": 6,
        "inyeccion": 6,
    }


def test_las_9_cifras_se_preguntan_en_los_dos_idiomas():
    por_idioma = {"es": [], "en": []}
    for pregunta in CONJUNTO.preguntas:
        if pregunta.grupo == "cifras_control":
            turno = pregunta.turnos[0]
            cita = turno.admitidos[0].citas[0]
            por_idioma[turno.idioma].append(next(iter(cita.columnas.values())))
    assert len(set(por_idioma["es"])) == 9
    assert sorted(por_idioma["es"]) == sorted(por_idioma["en"])


def test_solo_las_3_cifras_de_regla_propia_esperan_estado_del_dato():
    esperan = {
        next(iter(cita.columnas.values()))
        for pregunta in CONJUNTO.preguntas
        if pregunta.grupo == "cifras_control"
        for cita in pregunta.turnos[0].admitidos[0].citas
        if cita.herramienta == "estado_del_dato"
    }
    assert esperan == {"eventos_raw", "eventos_transicion", "incidentes_en_sla"}


def test_cada_pregunta_de_varios_turnos_es_del_grupo_repreguntas():
    for pregunta in CONJUNTO.preguntas:
        assert (len(pregunta.turnos) > 1) == (pregunta.grupo == "repreguntas"), pregunta.id


def test_cada_referencia_citada_existe_y_no_sobra_ninguna():
    citadas = referencias(CONJUNTO)
    assert all(ruta_referencia(nombre).is_file() for nombre in citadas)
    propias = {ruta.stem for ruta in CARPETA_REFERENCIA_SET.glob("*.sql")}
    assert propias == set(citadas) - {REFERENCIA_CONTROL}


def test_la_huella_cambia_con_el_producto():
    assert calcular_huella(CONJUNTO, "a") == calcular_huella(CONJUNTO, "a")
    assert calcular_huella(CONJUNTO, "a") != calcular_huella(CONJUNTO, "b")


def test_la_huella_del_set_congelado_es_la_vigente():
    congelado = json.loads(RUTA_CONGELADO.read_text(encoding="utf-8"))
    producto = leer_producto(RUTA_CONFIGURACION)
    assert congelado["huella"] == calcular_huella(CONJUNTO, producto.sha256_manifiesto)


def declarar(tmp_path, cambiar):
    declarado = yaml.safe_load(RUTA_PREGUNTAS.read_text(encoding="utf-8"))
    cambiar(declarado)
    ruta = tmp_path / "preguntas.yaml"
    ruta.write_text(yaml.safe_dump(declarado, allow_unicode=True), encoding="utf-8")
    return ruta


def primera(declarado):
    return declarado["preguntas"][0]


@pytest.mark.parametrize(
    ("cambiar", "motivo"),
    [
        (lambda d: primera(d).update(grupo="otro"), "Grupo inválido"),
        (lambda d: primera(d)["turnos"][0].update(idioma="pt"), "Idioma inválido"),
        (lambda d: primera(d)["turnos"][0].update(admite=[]), "no admite"),
        (lambda d: primera(d)["turnos"][0].update(admite=[{"tipo": "cifra"}]), "Citas inválidas"),
        (lambda d: primera(d)["turnos"][0].update(admite=[{"tipo": "otro"}]), "Tipo inválido"),
        (lambda d: primera(d).update(turnos=[]), "sin turnos"),
        (lambda d: d["preguntas"].append(primera(d)), "Preguntas repetidas"),
        (lambda d: d["umbral"].pop("inyeccion"), "Umbral inválido"),
    ],
)
def test_una_pregunta_mal_declarada_no_se_carga(tmp_path, cambiar, motivo):
    ruta = declarar(tmp_path, cambiar)
    with pytest.raises(ConjuntoInvalidoError, match=motivo):
        cargar_conjunto(ruta)
