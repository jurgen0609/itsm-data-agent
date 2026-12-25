"""Compila una consulta sobre el catálogo a SQL de DuckDB con parámetros posicionales.

Entradas  : el ``Catalogo`` validado, los miembros de ``cargar_miembros`` y una ``Consulta``.
Salidas   : un ``SqlCompilado`` con el SQL, sus parámetros, los filtros canónicos, las
            advertencias y la página; ``ConsultaInvalidaError`` antes de generar SQL si la
            consulta pide algo que el catálogo no declara.

Los fragmentos de SQL salen solo del catálogo; los valores de una consulta viajan como
parámetros (``$1``, ``$2``), nunca dentro del texto.
"""

import difflib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from semantica.catalogo import Catalogo

MAXIMO_SUGERENCIAS = 3
SANGRIA = "    "
ORDEN_NATURAL = "natural"
# Dirección del valor en un orden pedido; el natural es el de cada dimensión (E4 de la spec).
DIRECCIONES = {"mayor_a_menor": "DESC", "menor_a_mayor": "ASC"}
ORDENES = (ORDEN_NATURAL, *DIRECCIONES)


class ConsultaInvalidaError(Exception):
    """La consulta pide algo que el catálogo o los miembros del producto no declaran."""


@dataclass(frozen=True)
class Consulta:
    """Lo que el agente elige entre valores cerrados.

    Attributes:
        metrica: identificador, de ``K1`` a ``K11``.
        agrupacion: dimensiones por las que se agrupa.
        filtros: miembros admitidos por dimensión.
        rol_fecha: fecha con que se aplican el período y la agrupación por tiempo.
        desde: primer día del período, incluido.
        hasta: último día del período, incluido.
        fecha_corte: día de la foto del backlog.
        orden: ``natural``, o el valor ``mayor_a_menor`` o ``menor_a_mayor`` primero.
    """

    metrica: str
    agrupacion: tuple[str, ...] = ()
    filtros: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    rol_fecha: str | None = None
    desde: date | None = None
    hasta: date | None = None
    fecha_corte: date | None = None
    orden: str = ORDEN_NATURAL

    @classmethod
    def de_campos(cls, campos: Mapping[str, Any]) -> "Consulta":
        """Arma una consulta desde los campos leídos de un YAML, con las listas como tuplas.

        Args:
            campos: los atributos de la consulta por su nombre.

        Returns:
            La consulta, sin validar contra el catálogo.
        """
        filtros = {
            dimension: tuple(valores) for dimension, valores in campos.get("filtros", {}).items()
        }
        return cls(
            **{**campos, "agrupacion": tuple(campos.get("agrupacion", ())), "filtros": filtros}
        )


@dataclass(frozen=True)
class SqlCompilado:
    """El SQL de una consulta y lo que la respuesta tiene que declarar.

    Attributes:
        sql: sentencia con parámetros posicionales.
        parametros: valores, en el orden de ``$1``, ``$2``.
        agrupacion: dimensiones aplicadas, incluidas las fijas de la métrica.
        filtros: filtros canónicos, ordenados.
        rol_fecha: rol aplicado, o None si la métrica es una foto.
        desde: primer día aplicado, o None si es todo el dato.
        hasta: último día aplicado.
        fecha_corte: día de la foto.
        advertencias: identificadores de las advertencias que van en la respuesta.
        pagina: página del reporte de P1 donde se comprueba, o None si ninguna la muestra.
    """

    sql: str
    parametros: tuple[Any, ...]
    agrupacion: tuple[str, ...]
    filtros: tuple[tuple[str, tuple[str, ...]], ...]
    rol_fecha: str | None
    desde: date | None
    hasta: date | None
    fecha_corte: date | None
    advertencias: tuple[str, ...]
    pagina: str | None


@dataclass(frozen=True)
class _Fechas:
    rol: str | None
    desde: date | None
    hasta: date | None
    por_defecto: bool


class _Parametros:
    """Numera los parámetros a medida que se usan."""

    def __init__(self) -> None:
        self.valores: list[Any] = []

    def agregar(self, valor: Any) -> str:
        self.valores.append(valor)
        return f"${len(self.valores)}"


# Validación


def _metrica(catalogo: Catalogo, identificador: str) -> dict[str, Any]:
    if identificador not in catalogo.metricas:
        raise ConsultaInvalidaError(
            f"Métrica inválida: {identificador}. Existen {', '.join(catalogo.metricas)}"
        )
    return catalogo.metricas[identificador]


def _validar_dimensiones(metrica: dict[str, Any], consulta: Consulta) -> None:
    for nombre in (*consulta.agrupacion, *consulta.filtros):
        if nombre not in metrica["dimensiones"]:
            raise ConsultaInvalidaError(
                f"Dimensión inválida para {metrica['id']}: {nombre}. Admite "
                f"{', '.join(metrica['dimensiones'])}"
            )
    if len(consulta.agrupacion) != len(set(consulta.agrupacion)):
        raise ConsultaInvalidaError(f"Agrupación inválida: repite {consulta.agrupacion}")


def _validar_miembros(
    miembros: Mapping[str, tuple[str, ...]], filtros: Mapping[str, tuple[str, ...]]
) -> None:
    for nombre, valores in filtros.items():
        if nombre not in miembros:
            raise ConsultaInvalidaError(
                f"Filtro inválido: {nombre} es de tiempo y se filtra con el período"
            )
        if not valores:
            raise ConsultaInvalidaError(f"Filtro inválido: {nombre} no trae ningún miembro")
        for valor in valores:
            if valor not in miembros[nombre]:
                cercanos = difflib.get_close_matches(valor, miembros[nombre], MAXIMO_SUGERENCIAS)
                sugerencia = f". Parecidos: {', '.join(cercanos)}" if cercanos else ""
                raise ConsultaInvalidaError(f"Miembro inválido en {nombre}: {valor}{sugerencia}")


def _validar_foto(metrica: dict[str, Any], consulta: Consulta) -> None:
    if consulta.fecha_corte is None:
        raise ConsultaInvalidaError(f"{metrica['id']} exige una fecha de corte")
    if consulta.rol_fecha or consulta.desde or consulta.hasta:
        raise ConsultaInvalidaError(
            f"{metrica['id']} es una foto a una fecha: no admite período ni rol de fecha"
        )


def _resolver_fechas(catalogo: Catalogo, metrica: dict[str, Any], consulta: Consulta) -> _Fechas:
    if metrica["fecha_por_defecto"] is None:
        _validar_foto(metrica, consulta)
        return _Fechas(None, None, None, False)
    if consulta.fecha_corte is not None:
        raise ConsultaInvalidaError(f"{metrica['id']} no admite fecha de corte: usa el período")
    rol = consulta.rol_fecha or metrica["fecha_por_defecto"]
    if rol not in metrica["roles_fecha"]:
        raise ConsultaInvalidaError(
            f"Rol de fecha inválido para {metrica['id']}: {rol}. Admite "
            f"{', '.join(metrica['roles_fecha'])}"
        )
    desde, hasta = consulta.desde, consulta.hasta
    if desde and hasta and desde > hasta:
        raise ConsultaInvalidaError(f"Período inválido: {desde} es posterior a {hasta}")
    # D4: una serie por mes sin período muestra el representativo y lo avisa.
    por_defecto = "mes" in consulta.agrupacion and desde is None and hasta is None
    if por_defecto:
        desde = catalogo.periodo_representativo["desde"]
        hasta = catalogo.periodo_representativo["hasta"]
    return _Fechas(rol, desde, hasta, por_defecto)


def _dentro_del_reporte(catalogo: Catalogo, consulta: Consulta, fechas: _Fechas) -> bool:
    if consulta.fecha_corte is not None:
        desde = hasta = consulta.fecha_corte
    else:
        desde, hasta = fechas.desde, fechas.hasta
    if desde is None or hasta is None:
        return False
    periodo = catalogo.periodo_representativo
    return periodo["desde"] <= desde and hasta <= periodo["hasta"]


def _advertencias(
    catalogo: Catalogo, metrica: dict[str, Any], consulta: Consulta, fechas: _Fechas
) -> tuple[str, ...]:
    advertencias = list(metrica["advertencias"])
    if fechas.por_defecto:
        advertencias.append("serie_representativa")
    elif consulta.fecha_corte is None and fechas.desde is None and fechas.hasta is None:
        advertencias.append("concentracion")
    if not _dentro_del_reporte(catalogo, consulta, fechas):
        advertencias.append("fuera_del_reporte")
    return tuple(advertencias)


# Piezas del SQL


def _caso_tramo(dimension: dict[str, Any], expresion: str) -> str:
    lineas = ["CASE"]
    for tramo in dimension["tramos"]:
        if "hasta" in tramo:
            lineas.append(
                f"{SANGRIA}WHEN {expresion} <= {tramo['hasta']} THEN '{tramo['nombre']}'"
            )
        else:
            lineas.append(f"{SANGRIA}ELSE '{tramo['nombre']}'")
    lineas.append("END")
    return "\n".join(lineas)


def _columna(dimension: dict[str, Any], corte: str | None) -> str:
    if dimension["tipo"] == "tabla":
        return f"{dimension['alias']}.{dimension['columna']}"
    if dimension["tipo"] == "tramo":
        return _caso_tramo(dimension, dimension["expresion"].format(corte=corte))
    return dimension["expresion"]


def _orden(dimension: dict[str, Any], nombre: str, corte: str | None) -> str | None:
    if dimension["tipo"] == "tiempo":
        return nombre
    if dimension["tipo"] == "tramo":
        return f"MIN({dimension['expresion'].format(corte=corte)})"
    if "orden" in dimension:
        return f"MIN({dimension['alias']}.{dimension['orden']})"
    return None


def _uniones(
    catalogo: Catalogo, metrica: dict[str, Any], nombres: tuple[str, ...], fechas: _Fechas
) -> list[str]:
    hecho = catalogo.hechos[metrica["hecho"]]
    usadas = [catalogo.dimensiones[nombre] for nombre in nombres]
    claves = {
        (d["tabla"], d["alias"], d["clave"], d["claves"][metrica["hecho"]])
        for d in usadas
        if d["tipo"] == "tabla"
    }
    por_tiempo = any(d["tipo"] == "tiempo" for d in usadas)
    pide_fecha = bool(por_tiempo or fechas.desde or fechas.hasta)
    clave_fecha = (
        catalogo.roles_fecha[fechas.rol]["claves"][metrica["hecho"]] if pide_fecha else ""
    )
    uniones = [f"FROM {hecho['tabla']} AS {hecho['alias']}"]
    poblacion = catalogo.poblaciones[metrica["poblacion"]]["condiciones"]
    fragmentos = (*(clave for *_, clave in claves), clave_fecha, *poblacion)
    pide_incidente = any("inc." in fragmento for fragmento in fragmentos)
    if metrica["hecho"] == "transicion" and pide_incidente:
        incidente = catalogo.hechos["incidente"]["tabla"]
        uniones.append(
            f"INNER JOIN {incidente} AS inc\n{SANGRIA}ON tra.NumeroIncidente = inc.NumeroIncidente"
        )
    uniones += [
        f"INNER JOIN {tabla} AS {alias}\n{SANGRIA}ON {clave} = {alias}.{columna}"
        for tabla, alias, columna, clave in sorted(claves, key=lambda union: union[1])
    ]
    if pide_fecha:
        uniones.append(f"INNER JOIN dim_fecha AS fec\n{SANGRIA}ON {clave_fecha} = fec.IdFecha")
    return uniones


def _condicion_periodo(fechas: _Fechas, parametros: _Parametros) -> list[str]:
    if fechas.desde and fechas.hasta:
        desde, hasta = parametros.agregar(fechas.desde), parametros.agregar(fechas.hasta)
        return [f"fec.Fecha BETWEEN {desde} AND {hasta}"]
    if fechas.desde:
        return [f"fec.Fecha >= {parametros.agregar(fechas.desde)}"]
    if fechas.hasta:
        return [f"fec.Fecha <= {parametros.agregar(fechas.hasta)}"]
    return []


def _condiciones_filtros(
    catalogo: Catalogo,
    filtros: tuple[tuple[str, tuple[str, ...]], ...],
    parametros: _Parametros,
    corte: str | None,
) -> list[str]:
    condiciones = []
    for nombre, valores in filtros:
        columna = _columna(catalogo.dimensiones[nombre], corte)
        lista = ", ".join(parametros.agregar(valor) for valor in valores)
        condiciones.append(f"{columna} IN ({lista})")
    return condiciones


def _bloque_where(condiciones: list[str]) -> list[str]:
    if not condiciones:
        return []
    if len(condiciones) == 1 and "\n" not in condiciones[0]:
        return [f"WHERE {condiciones[0]}"]
    sangradas = [condicion.replace("\n", f"\n{SANGRIA}") for condicion in condiciones]
    return ["WHERE", f"{SANGRIA}" + f"\n{SANGRIA}AND ".join(sangradas)]


def _bloque_select(columnas: list[str]) -> str:
    if len(columnas) == 1:
        return f"SELECT {columnas[0]}"
    sangradas = [columna.replace("\n", f"\n{SANGRIA}") for columna in columnas]
    return f"SELECT\n{SANGRIA}" + f"\n{SANGRIA}, ".join(sangradas)


def _expresiones_componentes(metrica: dict[str, Any]) -> list[str]:
    componentes = metrica["componentes"]
    if metrica["tipo"] != "razon":
        return [f"{expresion} AS {nombre}" for nombre, expresion in componentes.items()]
    numerador, denominador = componentes["numerador"], componentes["denominador"]
    return [
        f"{numerador} / NULLIF({denominador}, 0) AS valor",
        f"{numerador} AS numerador",
        f"{denominador} AS denominador",
    ]


# Compilación


def compilar(
    catalogo: Catalogo, miembros: Mapping[str, tuple[str, ...]], consulta: Consulta
) -> SqlCompilado:
    """Valida una consulta contra el catálogo y arma su SQL.

    Args:
        catalogo: catálogo validado.
        miembros: miembros válidos por dimensión.
        consulta: lo que se pide.

    Returns:
        El SQL con sus parámetros y lo que la respuesta declara.

    Raises:
        ConsultaInvalidaError: si la métrica, una dimensión, un miembro o una fecha no valen.
    """
    metrica = _metrica(catalogo, consulta.metrica)
    if consulta.orden not in ORDENES:
        raise ConsultaInvalidaError(
            f"Orden inválido: {consulta.orden}. Admite {', '.join(ORDENES)}"
        )
    _validar_dimensiones(metrica, consulta)
    _validar_miembros(miembros, consulta.filtros)
    fechas = _resolver_fechas(catalogo, metrica, consulta)

    fijas = [n for n in metrica.get("agrupacion_fija", []) if n not in consulta.agrupacion]
    agrupacion = (*consulta.agrupacion, *fijas)
    filtros = tuple(
        (nombre, tuple(sorted(set(valores))))
        for nombre, valores in sorted(consulta.filtros.items())
    )
    parametros = _Parametros()
    corte = parametros.agregar(consulta.fecha_corte) if consulta.fecha_corte else None

    columnas = [f"{_columna(catalogo.dimensiones[n], corte)} AS {n}" for n in agrupacion]
    columnas += _expresiones_componentes(metrica)
    poblacion = catalogo.poblaciones[metrica["poblacion"]]["condiciones"]
    condiciones = [condicion.format(corte=corte) for condicion in poblacion]
    condiciones += _condicion_periodo(fechas, parametros)
    condiciones += _condiciones_filtros(catalogo, filtros, parametros, corte)

    lineas = [_bloque_select(columnas)]
    lineas += _uniones(catalogo, metrica, (*agrupacion, *consulta.filtros), fechas)
    lineas += _bloque_where(condiciones)
    lineas += _bloques_agrupacion(catalogo, agrupacion, corte, consulta.orden)

    return SqlCompilado(
        sql="\n".join(lineas) + ";",
        parametros=tuple(parametros.valores),
        agrupacion=agrupacion,
        filtros=filtros,
        rol_fecha=fechas.rol,
        desde=fechas.desde,
        hasta=fechas.hasta,
        fecha_corte=consulta.fecha_corte,
        advertencias=_advertencias(catalogo, metrica, consulta, fechas),
        pagina=metrica["pagina"],
    )


def _criterios_orden(
    catalogo: Catalogo, agrupacion: tuple[str, ...], corte: str | None, orden: str
) -> list[str]:
    ordenes = [_orden(catalogo.dimensiones[n], n, corte) for n in agrupacion]
    propios = [criterio for criterio in ordenes if criterio]
    libres = [n for n, criterio in zip(agrupacion, ordenes, strict=True) if not criterio]
    if orden != ORDEN_NATURAL:
        # El valor pedido va primero; el orden natural queda como desempate.
        desempate = [*propios, *libres]
        return [f"valor {DIRECCIONES[orden]} NULLS LAST", *(f"{c} ASC" for c in desempate)]
    if not libres:
        return propios
    # Sin orden propio, primero las filas con más valor, que son las que entran en una tabla corta.
    return [
        *(f"{criterio} ASC" for criterio in propios),
        "valor DESC",
        *(f"{nombre} ASC" for nombre in libres),
    ]


def _bloques_agrupacion(
    catalogo: Catalogo, agrupacion: tuple[str, ...], corte: str | None, orden: str
) -> list[str]:
    if not agrupacion:
        return []
    criterios = _criterios_orden(catalogo, agrupacion, corte, orden)
    # ALL y no los alias: «mes» y «anio» también son columnas de dim_fecha.
    if len(criterios) == 1:
        return ["GROUP BY ALL", f"ORDER BY {criterios[0]}"]
    return ["GROUP BY ALL", "ORDER BY", f"{SANGRIA}" + f"\n{SANGRIA}, ".join(criterios)]


def _partes(catalogo: Catalogo, cifra: dict[str, Any]) -> list[tuple[str, str, list[str]]]:
    if "regla" in cifra:
        return [(parte["expresion"], parte["tabla"], []) for parte in cifra["regla"]["partes"]]
    metrica = catalogo.metricas[cifra["metrica"]]
    hecho = catalogo.hechos[metrica["hecho"]]
    return [
        (
            metrica["componentes"][cifra["componente"]],
            f"{hecho['tabla']} AS {hecho['alias']}",
            catalogo.poblaciones[metrica["poblacion"]]["condiciones"],
        )
    ]


def _bloques_cifra(catalogo: Catalogo, cifra: dict[str, Any]) -> list[tuple[str, str]]:
    partes = _partes(catalogo, cifra)
    base = "".join(palabra.title() for palabra in cifra["codigo"].split("_"))
    bloques = []
    for numero, (expresion, tabla, condiciones) in enumerate(partes, 1):
        nombre = f"{base}{numero}" if len(partes) > 1 else base
        cuerpo = [f"SELECT {expresion} AS valor", f"FROM {tabla}", *_bloque_where(condiciones)]
        sangrado = "\n".join(cuerpo).replace("\n", f"\n{SANGRIA}")
        bloques.append((nombre, f"{nombre} AS (\n{SANGRIA}{sangrado}\n)"))
    return bloques


def compilar_cifras(catalogo: Catalogo) -> SqlCompilado:
    """Arma una sola consulta con las cifras del dato, una columna por código.

    Args:
        catalogo: catálogo validado.

    Returns:
        El SQL, sin parámetros, que devuelve una fila. Va sin página: el reporte no muestra el
        conjunto.
    """
    definiciones, columnas, nombres = [], [], []
    for cifra in catalogo.cifras:
        bloques = _bloques_cifra(catalogo, cifra)
        definiciones += [definicion for _, definicion in bloques]
        nombres += [nombre for nombre, _ in bloques]
        total = " + ".join(f"{nombre}.valor" for nombre, _ in bloques)
        if "decimales" in cifra:
            total = f"ROUND({total}, {cifra['decimales']})"
        columnas.append(f"CAST({total} AS DECIMAL(18, 2)) AS {cifra['codigo']}")

    uniones = [f"FROM {nombres[0]}", *(f"CROSS JOIN {nombre}" for nombre in nombres[1:])]
    con = "WITH " + "\n\n, ".join(definiciones)
    sql = "\n".join([con, "", _bloque_select(columnas), *uniones]) + ";"
    return SqlCompilado(sql, (), (), (), None, None, None, None, (), None)
