"""Carga y valida el catálogo semántico y lee del producto los miembros de cada dimensión.

Entradas  : ``semantica/metricas.yaml``, ``semantica/dimensiones.yaml`` y las tablas de dimensión
            de ``datos/gold.duckdb``.
Salidas   : un ``Catalogo`` con sus referencias comprobadas y los miembros válidos por dimensión;
            ``CatalogoInvalidoError`` si una referencia no existe o falta un texto.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import yaml

CARPETA_CATALOGO = Path(__file__).resolve().parent
RUTA_METRICAS = CARPETA_CATALOGO / "metricas.yaml"
RUTA_DIMENSIONES = CARPETA_CATALOGO / "dimensiones.yaml"
IDIOMAS = ("es", "en")
IDS_METRICAS = tuple(f"K{numero}" for numero in range(1, 12))
TIPOS_METRICA = ("razon", "conteo", "mediana", "promedio", "foto")


class CatalogoInvalidoError(Exception):
    """El catálogo declara una referencia que no existe o le falta un dato obligatorio."""


@dataclass(frozen=True)
class Catalogo:
    """El catálogo cargado: cada atributo es la sección del mismo nombre de los YAML.

    Attributes:
        fin_del_dato: último día con eventos.
        periodo_representativo: ``desde`` y ``hasta`` del período con casi todas las aperturas.
        reporte: ``url`` de Publish to web y ``paginas`` con su título.
        hechos: tabla, alias y grano de cada hecho.
        poblaciones: texto y condiciones SQL de cada población.
        advertencias: texto de cada advertencia por idioma.
        metricas: definición de cada métrica por su identificador.
        cifras: las cifras del dato, en el orden en que se calculan.
        roles_fecha: clave de cada rol de fecha en cada hecho.
        dimensiones: definición de cada dimensión por su nombre.
    """

    fin_del_dato: date
    periodo_representativo: dict[str, date]
    reporte: dict[str, Any]
    hechos: dict[str, Any]
    poblaciones: dict[str, Any]
    advertencias: dict[str, Any]
    metricas: dict[str, dict[str, Any]]
    cifras: tuple[dict[str, Any], ...]
    roles_fecha: dict[str, Any]
    dimensiones: dict[str, Any]

    def enlace(self, pagina: str) -> str:
        """Arma el enlace de Publish to web que abre una página del reporte de P1.

        Args:
            pagina: nombre interno de la página, de ``p1`` a ``p6``.

        Returns:
            La URL con ``pageName``.
        """
        return f"{self.reporte['url']}&pageName={pagina}"


# Validación


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise CatalogoInvalidoError(mensaje)


def _validar_textos(textos: dict[str, str], donde: str) -> None:
    faltan = [idioma for idioma in IDIOMAS if not textos.get(idioma)]
    _exigir(not faltan, f"Texto inválido en {donde}: falta {', '.join(faltan)}")


def _validar_componentes(metrica: dict[str, Any]) -> None:
    donde = metrica["id"]
    componentes = set(metrica["componentes"])
    esperados = {"numerador", "denominador"} if metrica["tipo"] == "razon" else {"valor"}
    _exigir(esperados <= componentes, f"Componentes inválidos en {donde}: {componentes}")
    # La respuesta muestra cada componente que no es el valor con su etiqueta (E4 de la spec).
    etiquetas = metrica.get("etiquetas", {})
    _exigir(
        set(etiquetas) == componentes - {"valor"},
        f"Etiquetas inválidas en {donde}: {', '.join(sorted(etiquetas)) or 'ninguna'}",
    )
    for componente, textos in etiquetas.items():
        _validar_textos(textos, f"{donde}.{componente}")


def _validar_dimensiones(metrica: dict[str, Any], catalogo: Catalogo) -> None:
    donde = metrica["id"]
    fijas = metrica.get("agrupacion_fija", [])
    _exigir(
        set(fijas) <= set(metrica["dimensiones"]), f"Agrupación fija inválida en {donde}: {fijas}"
    )
    for nombre in metrica["dimensiones"]:
        _exigir(nombre in catalogo.dimensiones, f"Dimensión inválida en {donde}: {nombre}")
        dimension = catalogo.dimensiones[nombre]
        if dimension["tipo"] == "tabla":
            _exigir(
                metrica["hecho"] in dimension["claves"],
                f"Dimensión inválida en {donde}: {nombre} no llega al hecho {metrica['hecho']}",
            )


def _validar_roles(metrica: dict[str, Any], catalogo: Catalogo) -> None:
    donde = metrica["id"]
    for rol in metrica["roles_fecha"]:
        _exigir(rol in catalogo.roles_fecha, f"Rol de fecha inválido en {donde}: {rol}")
        _exigir(
            metrica["hecho"] in catalogo.roles_fecha[rol]["claves"],
            f"Rol de fecha inválido en {donde}: {rol} no llega al hecho {metrica['hecho']}",
        )
    por_defecto = metrica["fecha_por_defecto"]
    _exigir(
        por_defecto is None or por_defecto in metrica["roles_fecha"],
        f"Fecha por defecto inválida en {donde}: {por_defecto}",
    )


def _validar_metrica(metrica: dict[str, Any], catalogo: Catalogo) -> None:
    donde = metrica["id"]
    _validar_textos(metrica["nombre"], donde)
    _validar_textos(metrica["definicion"], donde)
    _exigir(metrica["tipo"] in TIPOS_METRICA, f"Tipo inválido en {donde}: {metrica['tipo']}")
    _exigir(metrica["hecho"] in catalogo.hechos, f"Hecho inválido en {donde}")
    _exigir(metrica["poblacion"] in catalogo.poblaciones, f"Población inválida en {donde}")
    _exigir(metrica["pagina"] in catalogo.reporte["paginas"], f"Página inválida en {donde}")
    for advertencia in metrica["advertencias"]:
        _exigir(advertencia in catalogo.advertencias, f"Advertencia inválida en {donde}")
    _validar_componentes(metrica)
    _validar_dimensiones(metrica, catalogo)
    _validar_roles(metrica, catalogo)


def _validar_cifra(cifra: dict[str, Any], catalogo: Catalogo) -> None:
    donde = cifra["codigo"]
    _validar_textos(cifra["nombre"], donde)
    _exigir(("regla" in cifra) != ("metrica" in cifra), f"Origen inválido en {donde}")
    if "metrica" in cifra:
        metrica = catalogo.metricas.get(cifra["metrica"])
        _exigir(metrica is not None, f"Métrica inválida en {donde}: {cifra['metrica']}")
        _exigir(
            cifra["componente"] in metrica["componentes"],
            f"Componente inválido en {donde}: {cifra['componente']}",
        )


def validar(catalogo: Catalogo) -> None:
    """Comprueba las referencias entre las secciones del catálogo.

    Args:
        catalogo: catálogo recién cargado.

    Raises:
        CatalogoInvalidoError: si una referencia no existe, falta un texto o falta una métrica.
    """
    _exigir(
        tuple(catalogo.metricas) == IDS_METRICAS,
        f"Métricas inválidas en el catálogo: {', '.join(catalogo.metricas)}",
    )
    for nombre, textos in catalogo.advertencias.items():
        _validar_textos(textos, nombre)
    for metrica in catalogo.metricas.values():
        _validar_metrica(metrica, catalogo)
    for cifra in catalogo.cifras:
        _validar_cifra(cifra, catalogo)
    codigos = [cifra["codigo"] for cifra in catalogo.cifras]
    _exigir(len(codigos) == len(set(codigos)), f"Cifras repetidas: {codigos}")


# Carga


def cargar_catalogo(
    ruta_metricas: Path = RUTA_METRICAS, ruta_dimensiones: Path = RUTA_DIMENSIONES
) -> Catalogo:
    """Lee los dos YAML y valida el catálogo.

    Args:
        ruta_metricas: métricas, cifras, hechos, poblaciones y advertencias.
        ruta_dimensiones: dimensiones y roles de fecha.

    Returns:
        El catálogo validado.

    Raises:
        CatalogoInvalidoError: si el catálogo no es coherente.
    """
    metricas = yaml.safe_load(ruta_metricas.read_text(encoding="utf-8"))
    dimensiones = yaml.safe_load(ruta_dimensiones.read_text(encoding="utf-8"))
    ids = [metrica["id"] for metrica in metricas["metricas"]]
    _exigir(len(ids) == len(set(ids)), f"Métricas repetidas: {ids}")
    catalogo = Catalogo(
        fin_del_dato=metricas["fin_del_dato"],
        periodo_representativo=metricas["periodo_representativo"],
        reporte=metricas["reporte"],
        hechos=metricas["hechos"],
        poblaciones=metricas["poblaciones"],
        advertencias=metricas["advertencias"],
        metricas={metrica["id"]: metrica for metrica in metricas["metricas"]},
        cifras=tuple(metricas["cifras_del_dato"]),
        roles_fecha=dimensiones["roles_fecha"],
        dimensiones=dimensiones["dimensiones"],
    )
    validar(catalogo)
    return catalogo


def cargar_miembros(
    conexion: duckdb.DuckDBPyConnection, catalogo: Catalogo
) -> dict[str, tuple[str, ...]]:
    """Lee los miembros válidos de cada dimensión filtrable.

    Args:
        conexion: conexión de solo lectura al producto gold.
        catalogo: catálogo validado.

    Returns:
        Los miembros de cada dimensión de tabla o de tramo, ordenados.
    """
    miembros = {}
    for nombre, dimension in catalogo.dimensiones.items():
        if dimension["tipo"] == "tramo":
            miembros[nombre] = tuple(tramo["nombre"] for tramo in dimension["tramos"])
        elif dimension["tipo"] == "tabla":
            # Columna y tabla salen del catálogo versionado, no de una entrada.
            consulta = f"SELECT DISTINCT {dimension['columna']} FROM {dimension['tabla']};"  # noqa: S608
            miembros[nombre] = tuple(
                sorted(fila[0] for fila in conexion.execute(consulta).fetchall())
            )
    return miembros
