"""Pruebas del compilador sobre el producto gold: referencias, cifras del dato y SQL guardado.

Entradas  : ``datos/gold.duckdb`` y su manifiesto, ``evaluacion/referencia/``,
            ``pruebas/sql_compilado/`` y ``herramientas/sql/cifras_control.sql``.
Salidas   : ninguna; sin el producto descargado, las pruebas se saltan con el motivo.
"""

from datetime import date
from decimal import Decimal

import pytest
import sqlfluff

from herramientas.descargar_gold import (
    CARPETA_DATOS,
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    RAIZ,
    RUTA_CONFIGURACION,
    leer_manifiesto,
    leer_producto,
)
from herramientas.generar_sql_compilado import (
    CARPETA_COMPILADO,
    CARPETA_REFERENCIA,
    cargar_consultas,
    compilar_referencias,
)
from semantica.catalogo import cargar_catalogo, cargar_miembros
from semantica.compilador import Consulta, compilar, compilar_cifras

duckdb = pytest.importorskip("duckdb")

RUTA_BASE = CARPETA_DATOS / NOMBRE_BASE
RUTA_MANIFIESTO = CARPETA_DATOS / leer_producto(RUTA_CONFIGURACION).version / NOMBRE_MANIFIESTO
pytestmark = pytest.mark.skipif(
    not (RUTA_MANIFIESTO.is_file() and RUTA_BASE.is_file()),
    reason="Sin el producto gold: correr herramientas/descargar_gold.py",
)

CATALOGO = cargar_catalogo()
CONSULTAS = cargar_consultas()
MARZO, MAYO = date(2016, 3, 1), date(2016, 5, 31)
DECIMALES = 6


@pytest.fixture(scope="module")
def conexion():
    with duckdb.connect(str(RUTA_BASE), read_only=True) as abierta:
        yield abierta


@pytest.fixture(scope="module")
def miembros(conexion):
    return cargar_miembros(conexion, CATALOGO)


def leer_filas(conexion, sql, parametros=()):
    cursor = conexion.execute(sql, list(parametros))
    columnas = [descripcion[0] for descripcion in cursor.description]
    return [dict(zip(columnas, fila, strict=True)) for fila in cursor.fetchall()]


def normalizar(filas):
    """Ordena las filas y lleva los números a la misma precisión para compararlas."""
    return sorted(
        tuple(
            sorted(
                (columna, valor if isinstance(valor, str) else round(float(valor), DECIMALES))
                for columna, valor in fila.items()
            )
        )
        for fila in filas
    )


def consultar(conexion, miembros, consulta):
    compilado = compilar(CATALOGO, miembros, consulta)
    return leer_filas(conexion, compilado.sql, compilado.parametros)


def test_hay_una_consulta_de_referencia_por_metrica():
    assert [consulta.metrica for consulta in CONSULTAS.values()] == list(CATALOGO.metricas)
    assert {ruta.stem for ruta in CARPETA_REFERENCIA.glob("*.sql")} == set(CONSULTAS)


@pytest.mark.parametrize("nombre", CONSULTAS)
def test_la_metrica_compilada_cuadra_con_su_sql_de_referencia(conexion, miembros, nombre):
    sql = (CARPETA_REFERENCIA / f"{nombre}.sql").read_text(encoding="utf-8")
    esperadas = leer_filas(conexion, sql)
    assert esperadas
    obtenidas = consultar(conexion, miembros, CONSULTAS[nombre])
    assert normalizar(obtenidas) == normalizar(esperadas)


def test_las_9_cifras_compiladas_cuadran_con_el_manifiesto_y_con_cifras_control(conexion):
    manifiesto = leer_manifiesto(RUTA_MANIFIESTO.read_bytes())
    esperadas = {
        cifra["codigo"]: Decimal(cifra["valor"]) for cifra in manifiesto["cifras_control"]
    }
    control = RAIZ / "herramientas" / "sql" / "cifras_control.sql"
    compiladas = leer_filas(conexion, compilar_cifras(CATALOGO).sql)
    assert compiladas == [esperadas]
    assert compiladas == leer_filas(conexion, control.read_text(encoding="utf-8"))


def test_el_sql_guardado_es_el_que_emite_el_compilador(miembros):
    textos = compilar_referencias(CATALOGO, miembros)
    guardados = {
        ruta.stem: ruta.read_text(encoding="utf-8") for ruta in CARPETA_COMPILADO.glob("*.sql")
    }
    assert guardados == textos


def consultas_de_cada_dimension(miembros):
    """Cada métrica, sin agrupar y con cada dimensión que admite, agrupada y filtrada."""
    for identificador, metrica in CATALOGO.metricas.items():
        corte = MAYO if metrica["fecha_por_defecto"] is None else None
        yield Consulta(identificador, fecha_corte=corte)
        yield Consulta(identificador, tuple(metrica["dimensiones"][:3]), fecha_corte=corte)
        for dimension in metrica["dimensiones"]:
            yield Consulta(identificador, (dimension,), fecha_corte=corte)
            if dimension in miembros:
                filtro = {dimension: miembros[dimension][:2]}
                yield Consulta(identificador, filtros=filtro, fecha_corte=corte)


def test_cada_combinacion_corre_y_pasa_sqlfluff(conexion, miembros):
    textos = set()
    for consulta in consultas_de_cada_dimension(miembros):
        compilado = compilar(CATALOGO, miembros, consulta)
        conexion.execute(compilado.sql, list(compilado.parametros)).fetchall()
        textos.add(compilado.sql)
    fallas = {
        (falla["code"], texto)
        for texto in textos
        for falla in sqlfluff.lint(f"{texto}\n", config_path=str(RAIZ / ".sqlfluff"))
    }
    assert not fallas


# Contraste independiente, de marzo a mayo de 2016: periodos.representativo de
# reporte/diseno/prototipo/datos.json de P1 y, para K8, el README de P1, medido en su modelo.
@pytest.mark.parametrize(
    ("identificador", "columnas"),
    [
        ("K1", {"numerador": 15462, "denominador": 23350}),
        ("K2", {"valor": 23350 - 15462}),
        ("K3", {"valor": 6.70835, "p90": 287.90333}),
        ("K4", {"valor": 92.69985318}),
        ("K7", {"numerador": 23029, "denominador": 24437}),
        ("K8", {"valor": 15377}),
        ("K9", {"numerador": 234, "denominador": 23350}),
        ("K10", {"valor": 0.35679446}),
        ("K11", {"valor": 24437}),
    ],
)
def test_marzo_a_mayo_cuadra_con_el_reporte_de_p1(conexion, miembros, identificador, columnas):
    consulta = Consulta(identificador, desde=MARZO, hasta=MAYO)
    fila = consultar(conexion, miembros, consulta)[0]
    assert {nombre: float(fila[nombre]) for nombre in columnas} == pytest.approx(columnas)


def test_el_backlog_y_su_antiguedad_cuadran_con_el_reporte_de_p1(conexion, miembros):
    assert consultar(conexion, miembros, Consulta("K5", fecha_corte=MAYO)) == [{"valor": 1246}]
    tramos = consultar(conexion, miembros, Consulta("K6", fecha_corte=MAYO))
    assert [(fila["tramo_antiguedad"], fila["valor"]) for fila in tramos] == [
        ("0 a 1 días", 236),
        ("2 a 7 días", 150),
        ("8 a 30 días", 448),
        ("Más de 30 días", 412),
    ]


def test_los_traspasos_por_destino_salen_de_lo_resuelto_en_el_periodo(conexion, miembros):
    consulta = Consulta(
        "K8",
        ("grupo_destino",),
        {"grupo_origen": ("Group 20",)},
        desde=MARZO,
        hasta=MAYO,
    )
    por_destino = {
        fila["grupo_destino"]: fila["valor"] for fila in consultar(conexion, miembros, consulta)
    }
    assert (por_destino["Group 24"], por_destino["Group 25"], por_destino["Group 28"]) == (
        175,
        227,
        138,
    )


def test_los_traspasos_entre_los_grupos_20_y_70_cuadran_con_el_reporte_de_p1(conexion, miembros):
    par = ("Group 20", "Group 70")
    consulta = Consulta(
        "K8", filtros={"grupo_origen": par, "grupo_destino": par}, desde=MARZO, hasta=MAYO
    )
    assert consultar(conexion, miembros, consulta)[0]["valor"] == 1539


def test_los_traspasos_cuentan_aparte_los_cambios_sin_grupo(conexion, miembros):
    assert consultar(conexion, miembros, Consulta("K8")) == [
        {"valor": 17910, "cambios_sin_grupo": 5407}
    ]
