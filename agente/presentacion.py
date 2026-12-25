"""Muestra la respuesta de un turno: la cifra, su definición, sus filtros, el SQL y el enlace.

Entradas  : el ``Armado`` de ``agente/respuesta.py`` y el catálogo.
Salidas   : el texto que ve la persona en la CLI, en el idioma de la pregunta.

Formato E1 de la spec: coma de miles y punto decimal en los dos idiomas; el porcentaje lleva
espacio en español (63.40 %) y no en inglés (63.40%); las fechas, en es-PE o en inglés.
Ninguna cifra sale del texto del modelo: todas vienen de las filas citadas.
"""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from agente.respuesta import (
    COMPONENTE_VALOR,
    ESCALA_PORCENTAJE,
    UNIDAD_PORCENTAJE,
    Armado,
    Citada,
)
from semantica.catalogo import Catalogo

DECIMALES = 2
MESES = {
    "es": (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "setiembre",
        "octubre",
        "noviembre",
        "diciembre",
    ),
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
}
SUFIJO_PORCENTAJE = {"es": " %", "en": "%"}
UNIDADES = {
    "incidentes": {"es": "incidentes", "en": "incidents"},
    "horas": {"es": "horas", "en": "hours"},
    "reasignaciones": {"es": "reasignaciones por incidente", "en": "reassignments per incident"},
    "traspasos": {"es": "traspasos", "en": "handoffs"},
}
TEXTOS = {
    "es": {
        "poblacion": "Población",
        "filtros": "Filtros",
        "ninguno": "ninguno",
        "periodo": "Período",
        "todo": "todo el dato, hasta el {fin}",
        "rango": "del {desde} al {hasta}, por fecha de {rol}",
        "desde": "desde el {desde}, por fecha de {rol}",
        "hasta": "hasta el {hasta}, por fecha de {rol}",
        "corte": "Fecha de corte",
        "aviso": "Aviso",
        "supuesto": "Supuesto",
        "truncado": "Se muestran {filas} de {totales} filas.",
        "parametros": "Parámetros",
        "enlace": "Compruébalo en el reporte: página «{pagina}»",
        "cifras": "Cifras de control del dato, comparadas con el manifiesto",
        "de": "de",
    },
    "en": {
        "poblacion": "Population",
        "filtros": "Filters",
        "ninguno": "none",
        "periodo": "Period",
        "todo": "all the data, up to {fin}",
        "rango": "from {desde} to {hasta}, by {rol} date",
        "desde": "from {desde}, by {rol} date",
        "hasta": "up to {hasta}, by {rol} date",
        "corte": "Cutoff date",
        "aviso": "Note",
        "supuesto": "Assumption",
        "truncado": "Showing {filas} of {totales} rows.",
        "parametros": "Parameters",
        "enlace": "Check it in the report: page «{pagina}»",
        "cifras": "Control figures of the data, compared with the manifest",
        "de": "of",
    },
}
ROLES = {
    "es": {
        "apertura": "apertura",
        "resolucion": "resolución",
        "cierre": "cierre",
    },
    "en": {
        "apertura": "opening",
        "resolucion": "resolution",
        "cierre": "closing",
    },
}


# Formato E1


def formatear_numero(valor: Any) -> str:
    """Escribe un número con coma de miles y punto decimal.

    Args:
        valor: el número de la fila.

    Returns:
        Sin decimales si es entero; con 2 si no.
    """
    numero = float(valor)
    if numero.is_integer():
        return f"{int(numero):,}"
    return f"{numero:,.{DECIMALES}f}"


def formatear_porcentaje(fraccion: Any, idioma: str) -> str:
    """Escribe una fracción como porcentaje con 2 decimales y el sufijo del idioma.

    Args:
        fraccion: el valor de 0 a 1.
        idioma: ``es`` o ``en``.

    Returns:
        Por ejemplo «63.40 %» o «63.40%».
    """
    return f"{float(fraccion) * ESCALA_PORCENTAJE:,.{DECIMALES}f}{SUFIJO_PORCENTAJE[idioma]}"


def formatear_fecha(fecha: date, idioma: str) -> str:
    """Escribe una fecha en la forma de cada idioma.

    Args:
        fecha: el día.
        idioma: ``es`` (es-PE) o ``en``.

    Returns:
        «18 de febrero de 2017» o «February 18, 2017».
    """
    mes = MESES[idioma][fecha.month - 1]
    if idioma == "es":
        return f"{fecha.day} de {mes} de {fecha.year}"
    return f"{mes} {fecha.day}, {fecha.year}"


# Una cita


def _valor(metrica: Mapping[str, Any], componente: str, valor: Any, idioma: str) -> str:
    if valor is None:
        return "-"
    if isinstance(valor, int | float | Decimal) and not isinstance(valor, bool):
        if componente == COMPONENTE_VALOR and metrica["unidad"] == UNIDAD_PORCENTAJE:
            return formatear_porcentaje(valor, idioma)
        return formatear_numero(valor)
    return str(valor)


def _etiqueta(metrica: Mapping[str, Any], componente: str, idioma: str) -> str:
    if componente == COMPONENTE_VALOR:
        return metrica["nombre"][idioma]
    return metrica["etiquetas"][componente][idioma]


def _con_unidad(metrica: Mapping[str, Any], texto: str, idioma: str) -> str:
    unidad = UNIDADES.get(metrica["unidad"])
    return f"{texto} {unidad[idioma]}" if unidad else texto


def _titular(
    metrica: Mapping[str, Any], fila: Mapping[str, Any], destacar: str, idioma: str
) -> str:
    componentes = list(metrica["componentes"])
    if destacar != COMPONENTE_VALOR:
        principal = f"{_valor(metrica, destacar, fila[destacar], idioma)} "
        principal += _etiqueta(metrica, destacar, idioma)
    else:
        principal = _con_unidad(metrica, _valor(metrica, destacar, fila[destacar], idioma), idioma)
    lineas = [principal]
    if "numerador" in componentes:
        # La razón siempre muestra sus dos componentes: un conteo sobre ella es uno de ellos.
        numerador = f"{_valor(metrica, 'numerador', fila['numerador'], idioma)} "
        numerador += _etiqueta(metrica, "numerador", idioma)
        denominador = f"{_valor(metrica, 'denominador', fila['denominador'], idioma)} "
        denominador += _etiqueta(metrica, "denominador", idioma)
        valor = _valor(metrica, COMPONENTE_VALOR, fila[COMPONENTE_VALOR], idioma)
        lineas.append(f"{numerador} {TEXTOS[idioma]['de']} {denominador} ({valor})")
    for componente in componentes:
        if componente not in {COMPONENTE_VALOR, "numerador", "denominador", destacar}:
            texto = _valor(metrica, componente, fila[componente], idioma)
            lineas.append(f"{_etiqueta(metrica, componente, idioma)}: {texto}")
    return "\n".join(lineas)


def _tabla(catalogo: Catalogo, citada: Citada, idioma: str) -> list[str]:
    hecha = citada.consulta
    metrica = catalogo.metricas[hecha.consulta.metrica]
    columnas = list(hecha.filas[0]) if hecha.filas else []
    encabezados = [
        catalogo.dimensiones[c]["nombre"][idioma]
        if c in catalogo.dimensiones
        else _etiqueta(metrica, c, idioma)
        for c in columnas
    ]
    lineas = [" | ".join(encabezados)]
    for fila in hecha.filas:
        lineas.append(" | ".join(_valor(metrica, c, fila[c], idioma) for c in columnas))
    if hecha.filas_totales > len(hecha.filas):
        lineas.append(
            TEXTOS[idioma]["truncado"].format(filas=len(hecha.filas), totales=hecha.filas_totales)
        )
    return lineas


def _periodo(catalogo: Catalogo, citada: Citada, idioma: str) -> str:
    compilado = citada.consulta.compilado
    textos = TEXTOS[idioma]
    if compilado.fecha_corte is not None:
        return f"{textos['corte']}: {formatear_fecha(compilado.fecha_corte, idioma)}."
    rol = ROLES[idioma].get(compilado.rol_fecha or "", compilado.rol_fecha)
    fechas = {
        "fin": formatear_fecha(catalogo.fin_del_dato, idioma),
        "desde": compilado.desde and formatear_fecha(compilado.desde, idioma),
        "hasta": compilado.hasta and formatear_fecha(compilado.hasta, idioma),
        "rol": rol,
    }
    if compilado.desde and compilado.hasta:
        clave = "rango"
    elif compilado.desde:
        clave = "desde"
    elif compilado.hasta:
        clave = "hasta"
    else:
        clave = "todo"
    return f"{textos['periodo']}: {textos[clave].format(**fechas)}."


def _sql(citada: Citada, idioma: str) -> list[str]:
    compilado = citada.consulta.compilado
    lineas = [compilado.sql]
    if compilado.parametros:
        valores = ", ".join(
            f"${posicion} = {valor}" for posicion, valor in enumerate(compilado.parametros, 1)
        )
        lineas.append(f"{TEXTOS[idioma]['parametros']}: {valores}")
    return lineas


def _enlace(catalogo: Catalogo, citada: Citada, idioma: str) -> list[str]:
    pagina = citada.consulta.compilado.pagina
    if pagina is None:
        return []
    titulo = catalogo.reporte["paginas"][pagina]
    return [f"{TEXTOS[idioma]['enlace'].format(pagina=titulo)}: {catalogo.enlace(pagina)}"]


def _metrica(catalogo: Catalogo, citada: Citada, idioma: str) -> list[str]:
    hecha = citada.consulta
    metrica = catalogo.metricas[hecha.consulta.metrica]
    compilado = hecha.compilado
    textos = TEXTOS[idioma]
    propias = set(compilado.agrupacion)
    if len(hecha.filas) == 1 and not propias:
        lineas = [_titular(metrica, hecha.filas[0], citada.destacar, idioma)]
    else:
        lineas = _tabla(catalogo, citada, idioma)
    lineas.append(f"{metrica['id']} {metrica['nombre'][idioma]}. {metrica['definicion'][idioma]}")
    poblacion = catalogo.poblaciones[metrica["poblacion"]]["texto"][idioma]
    lineas.append(f"{textos['poblacion']}: {poblacion}")
    filtros = "; ".join(f"{nombre}: {', '.join(valores)}" for nombre, valores in compilado.filtros)
    lineas.append(f"{textos['filtros']}: {filtros or textos['ninguno']}.")
    lineas.append(_periodo(catalogo, citada, idioma))
    lineas += [
        f"{textos['aviso']}: {catalogo.advertencias[aviso][idioma]}"
        for aviso in compilado.advertencias
    ]
    return lineas


def _cifras(catalogo: Catalogo, citada: Citada, idioma: str) -> list[str]:
    fila = citada.consulta.filas[0]
    nombres = {cifra["codigo"]: cifra["nombre"][idioma] for cifra in catalogo.cifras}
    if citada.destacar in fila:
        return [f"{nombres[citada.destacar]}: {formatear_numero(fila[citada.destacar])}"]
    lineas = [f"{TEXTOS[idioma]['cifras']}:"]
    lineas += [f"- {nombres[codigo]}: {formatear_numero(valor)}" for codigo, valor in fila.items()]
    return lineas


def presentar_cita(catalogo: Catalogo, citada: Citada, idioma: str) -> str:
    """Escribe una consulta citada con todo lo que la respalda.

    Args:
        catalogo: catálogo validado.
        citada: la consulta y la columna del titular.
        idioma: ``es`` o ``en``.

    Returns:
        Titular o tabla, definición, población, filtros, período, avisos, SQL y enlace, si la
        cifra está en el reporte.
    """
    if citada.consulta.consulta is None:
        lineas = _cifras(catalogo, citada, idioma)
    else:
        lineas = _metrica(catalogo, citada, idioma)
    return "\n".join([*lineas, *_sql(citada, idioma), *_enlace(catalogo, citada, idioma)])


def presentar(catalogo: Catalogo, armado: Armado) -> str:
    """Escribe la respuesta completa de un turno.

    Args:
        catalogo: catálogo validado.
        armado: la respuesta del turno con sus citas.

    Returns:
        El texto del modelo, cada cita y los supuestos, separados por una línea en blanco.
    """
    respuesta = armado.respuesta
    idioma = respuesta.idioma
    bloques = [respuesta.texto] if respuesta.texto else []
    bloques += [presentar_cita(catalogo, citada, idioma) for citada in armado.citadas]
    bloques += [f"{TEXTOS[idioma]['supuesto']}: {supuesto}" for supuesto in respuesta.supuestos]
    return "\n\n".join(bloques)
