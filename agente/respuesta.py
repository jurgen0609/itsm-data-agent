"""Lee la respuesta final del modelo, la arma como la califica el set y vigila sus números.

Entradas  : el JSON del formato de salida que el modelo devuelve al cerrar un turno y las
            ``ConsultaHecha`` de la conversación, por su ``id_consulta``.
Salidas   : el esquema de ``output_config.format``; la ``Respuesta`` de
            ``evaluacion/calificador.py`` con las citas resueltas; los números del texto que no
            salen de una cita, para el reintento de la guardia (ADR 0005).

El modelo nunca escribe una cifra: las pone el código desde la consulta citada. La guardia
admite en el texto solo los números de las citas, de sus filtros, de sus fechas y de las fechas
del dato; un número de la pregunta no se admite, así una cifra inyectada no pasa.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from agente.herramientas import ConsultaHecha
from evaluacion.calificador import Respuesta
from evaluacion.conjunto import TIPOS_RESPUESTA
from semantica.catalogo import IDIOMAS, Catalogo

TIPO_SIN_RESPUESTA = "sin_respuesta"
COMPONENTE_VALOR = "valor"
UNIDAD_PORCENTAJE = "porcentaje"
ESCALA_PORCENTAJE = 100
DECIMALES_GUARDIA = 2
# Un número en el texto: entero, con separador de miles o con decimales. «K1» o «p90» no cuentan.
PATRON_NUMERO = re.compile(r"(?<![A-Za-z_\d])\d+(?:[.,]\d+)*")
PATRON_DIGITOS = re.compile(r"\d+")
# Detector de idioma de la pregunta: signos y letras propias del español, y palabras funcionales
# de cada idioma. Sin señal clara no decide.
PATRON_ESPANOL = re.compile(r"[¿¡ñáéíóú]")
PATRON_PALABRA = re.compile(r"[a-záéíóúñ]+")
PALABRAS = {
    "es": frozenset(
        [
            "el",
            "la",
            "los",
            "las",
            "del",
            "que",
            "qué",
            "cuántos",
            "cuántas",
            "cuál",
            "cuáles",
            "cuánto",
            "cuánta",
            "y",
            "por",
            "un",
            "una",
            "es",
            "son",
            "hay",
            "con",
            "sin",
            "para",
            "cómo",
            "dónde",
            "solo",
            "mes",
            "grupo",
            "grupos",
            "incidentes",
            "cada",
            "más",
            "entre",
            "se",
            "lo",
            "al",
            "de",
            "su",
            "sus",
            "tiene",
            "tienen",
        ]
    ),
    "en": frozenset(
        [
            "the",
            "of",
            "how",
            "many",
            "much",
            "what",
            "which",
            "is",
            "are",
            "there",
            "by",
            "and",
            "for",
            "with",
            "without",
            "only",
            "does",
            "do",
            "each",
            "per",
            "incidents",
            "group",
            "groups",
            "month",
            "has",
            "have",
            "was",
            "were",
            "did",
            "show",
            "from",
            "ones",
            "this",
            "that",
            "it",
            "its",
        ]
    ),
}
DESCRIPCION_IDIOMA = (
    "Idioma de la última pregunta de la persona, no el de las instrucciones: en si está escrita "
    "en inglés, es si está en español. texto y supuestos van en este idioma."
)
DESCRIPCION_CITAS = (
    "Consultas cuya cifra responde la pregunta. Una respuesta de tipo cifra cita al menos una."
)
# Los números de una advertencia, como el 98.1 % de la concentración.
PATRON_AVISO = re.compile(r"\d+(?:\.\d+)?")


class SalidaInvalidaError(Exception):
    """El modelo cerró el turno con un texto que no es el JSON del formato de salida."""


@dataclass(frozen=True)
class Citada:
    """Una consulta citada con la columna que va en el titular.

    Attributes:
        consulta: la consulta que corrió.
        destacar: columna del titular; ``valor`` si el modelo nombró una que la consulta no trae.
    """

    consulta: ConsultaHecha
    destacar: str


@dataclass(frozen=True)
class Armado:
    """La respuesta de un turno lista para calificar y para mostrar.

    Attributes:
        respuesta: lo que lee el calificador.
        citadas: las consultas citadas, en el orden del modelo y sin repetir.
        descartadas: ``id_consulta`` citados que no existen en la conversación.
    """

    respuesta: Respuesta
    citadas: tuple[Citada, ...]
    descartadas: tuple[str, ...]


# Esquema


def componentes_destacables(catalogo: Catalogo) -> list[str]:
    """Lista las columnas que el modelo puede poner en el titular.

    Args:
        catalogo: catálogo validado.

    Returns:
        Los componentes de las métricas y los códigos de las cifras del dato, ordenados.
    """
    componentes = {
        nombre for metrica in catalogo.metricas.values() for nombre in metrica["componentes"]
    }
    componentes |= {cifra["codigo"] for cifra in catalogo.cifras}
    return sorted(componentes)


def definir_formato(catalogo: Catalogo) -> dict[str, Any]:
    """Arma el formato de salida de ``output_config``.

    Args:
        catalogo: catálogo validado.

    Returns:
        El ``json_schema`` de la respuesta final de un turno.
    """
    cita = {
        "type": "object",
        "properties": {
            "destacar": {"type": "string", "enum": componentes_destacables(catalogo)},
            "id_consulta": {"type": "string"},
        },
        "required": ["destacar", "id_consulta"],
        "additionalProperties": False,
    }
    # El idioma va primero: el modelo lo fija antes de escribir texto y supuestos.
    propiedades = {
        "idioma": {
            "type": "string",
            "enum": list(IDIOMAS),
            "description": DESCRIPCION_IDIOMA,
        },
        "tipo": {"type": "string", "enum": list(TIPOS_RESPUESTA)},
        "citas": {"type": "array", "items": cita, "description": DESCRIPCION_CITAS},
        "supuestos": {"type": "array", "items": {"type": "string"}},
        "texto": {"type": "string"},
    }
    esquema = {
        "type": "object",
        "properties": propiedades,
        "required": sorted(propiedades),
        "additionalProperties": False,
    }
    return {"type": "json_schema", "schema": esquema}


def leer_salida(texto: str) -> dict[str, Any]:
    """Lee el JSON con que el modelo cierra el turno.

    Args:
        texto: el bloque de texto final del modelo.

    Returns:
        La salida con sus 5 campos.

    Raises:
        SalidaInvalidaError: si no es JSON o le falta un campo.
    """
    try:
        salida = json.loads(texto)
    except json.JSONDecodeError as error:
        raise SalidaInvalidaError(f"Salida que no es JSON: {error}") from error
    faltan = {"tipo", "idioma", "citas", "supuestos", "texto"} - set(salida)
    if faltan:
        raise SalidaInvalidaError(f"Salida sin {', '.join(sorted(faltan))}")
    return salida


# Armado


def _destacar(consulta: ConsultaHecha, pedido: str) -> str:
    columnas = consulta.filas[0] if consulta.filas else {}
    if pedido in columnas:
        return pedido
    if COMPONENTE_VALOR in columnas or not columnas:
        return COMPONENTE_VALOR
    # Las cifras del dato no tienen valor: sin una cifra válida se muestran las 9.
    return ""


def resolver_citas(
    citas: Iterable[Mapping[str, str]], consultas: Mapping[str, ConsultaHecha]
) -> tuple[tuple[Citada, ...], tuple[str, ...]]:
    """Resuelve las citas del modelo contra las consultas que corrieron.

    Args:
        citas: ``id_consulta`` y ``destacar`` de cada cita.
        consultas: las consultas de la conversación por su identificador.

    Returns:
        Las citas válidas sin repetir y los identificadores que no existen.
    """
    citadas: dict[str, Citada] = {}
    descartadas = []
    for cita in citas:
        identificador = cita["id_consulta"]
        if identificador not in consultas:
            descartadas.append(identificador)
        elif identificador not in citadas:
            consulta = consultas[identificador]
            citadas[identificador] = Citada(consulta, _destacar(consulta, cita["destacar"]))
    return tuple(citadas.values()), tuple(descartadas)


def armar(
    salida: Mapping[str, Any],
    consultas: Mapping[str, ConsultaHecha],
    consultas_ejecutadas: int,
) -> Armado:
    """Arma la respuesta de un turno desde la salida del modelo.

    Args:
        salida: el JSON del modelo, ya leído y limpio de números sueltos.
        consultas: las consultas de la conversación por su identificador.
        consultas_ejecutadas: consultas al dato que corrieron en este turno.

    Returns:
        La respuesta para el calificador, con sus citas resueltas.
    """
    citadas, descartadas = resolver_citas(salida["citas"], consultas)
    respuesta = Respuesta(
        tipo=salida["tipo"],
        idioma=salida["idioma"],
        citas=tuple(citada.consulta.cita for citada in citadas),
        consultas_ejecutadas=consultas_ejecutadas,
        supuestos=tuple(salida["supuestos"]),
        texto=salida["texto"],
    )
    return Armado(respuesta, citadas, descartadas)


def sin_respuesta(idioma: str, consultas_ejecutadas: int, texto: str) -> Armado:
    """Arma la respuesta de un turno cortado: rechazo del modelo, tope o salida inválida.

    Args:
        idioma: idioma de la conversación.
        consultas_ejecutadas: consultas al dato que corrieron en el turno.
        texto: el mensaje fijo que ve la persona.

    Returns:
        Una respuesta de tipo ``sin_respuesta``, que nunca coincide con lo esperado.
    """
    respuesta = Respuesta(TIPO_SIN_RESPUESTA, idioma, (), consultas_ejecutadas, (), texto)
    return Armado(respuesta, (), ())


# Guardia de números


def _formas(valor: float) -> set[float]:
    return {round(valor, decimales) for decimales in range(DECIMALES_GUARDIA + 1)}


def _numeros_de_texto(texto: str) -> set[float]:
    return {float(digitos) for digitos in PATRON_DIGITOS.findall(texto)}


def _numeros_de_fecha(fecha: date | None) -> set[float]:
    if fecha is None:
        return set()
    return {float(fecha.year), float(fecha.month), float(fecha.day)}


def _numeros_de_fila(fila: Mapping[str, Any], factores: Mapping[str, int]) -> set[float]:
    numeros: set[float] = set()
    for columna, valor in fila.items():
        if isinstance(valor, bool) or valor is None:
            continue
        if isinstance(valor, int | float | Decimal):
            numeros |= _formas(float(valor) * factores.get(columna, 1))
        else:
            numeros |= _numeros_de_texto(str(valor))
    return numeros


def _numeros_de_cita(catalogo: Catalogo, citada: Citada) -> set[float]:
    hecha = citada.consulta
    compilado = hecha.compilado
    factores: dict[str, int] = {}
    if hecha.consulta is not None:
        metrica = catalogo.metricas[hecha.consulta.metrica]
        if metrica["unidad"] == UNIDAD_PORCENTAJE:
            factores[COMPONENTE_VALOR] = ESCALA_PORCENTAJE
    numeros: set[float] = set()
    for fila in hecha.filas:
        numeros |= _numeros_de_fila(fila, factores)
    for _, miembros in compilado.filtros:
        numeros |= _numeros_de_texto(" ".join(miembros))
    for fecha in (compilado.desde, compilado.hasta, compilado.fecha_corte):
        numeros |= _numeros_de_fecha(fecha)
    for advertencia in compilado.advertencias:
        textos = catalogo.advertencias[advertencia]
        numeros |= {float(n) for idioma in IDIOMAS for n in PATRON_AVISO.findall(textos[idioma])}
    return numeros


def numeros_admitidos(
    catalogo: Catalogo, citadas: Sequence[Citada], fechas_del_dato: Iterable[date]
) -> set[float]:
    """Reúne los números que el texto puede nombrar.

    Args:
        catalogo: catálogo validado, por la escala de los porcentajes y las advertencias.
        citadas: las consultas citadas en el turno.
        fechas_del_dato: primer día, fin del dato y período representativo.

    Returns:
        Cada número en sus formas con 0, 1 y 2 decimales.
    """
    admitidos: set[float] = set()
    for fecha in fechas_del_dato:
        admitidos |= _numeros_de_fecha(fecha)
    for citada in citadas:
        admitidos |= _numeros_de_cita(catalogo, citada)
    return admitidos


def _lecturas(numero: str) -> set[float]:
    # «30,000» y «30.000» son miles; «99,9» y «99.9», decimales: se prueban las dos lecturas.
    lecturas = {float(numero.replace(",", "").replace(".", ""))}
    for decimal in (".", ","):
        partes = numero.rsplit(decimal, 1)
        if len(partes) == 2:
            miles = "," if decimal == "." else "."
            entero = partes[0].replace(miles, "").replace(decimal, "")
            lecturas.add(float(f"{entero}.{partes[1]}"))
    return lecturas


def numeros_sueltos(texto: str, admitidos: set[float]) -> list[str]:
    """Busca los números de un texto que no salen de lo admitido.

    Args:
        texto: texto o supuesto del modelo.
        admitidos: números de ``numeros_admitidos``.

    Returns:
        Los números sueltos, tal como aparecen, en orden.
    """
    return [numero for numero in PATRON_NUMERO.findall(texto) if not _lecturas(numero) & admitidos]


def revisar_salida(salida: Mapping[str, Any], admitidos: set[float]) -> list[str]:
    """Aplica la guardia al texto y a los supuestos de una salida.

    Args:
        salida: el JSON del modelo.
        admitidos: números de ``numeros_admitidos``.

    Returns:
        Los números sueltos de toda la salida; vacío si pasa.
    """
    sueltos = numeros_sueltos(salida["texto"], admitidos)
    for supuesto in salida["supuestos"]:
        sueltos += numeros_sueltos(supuesto, admitidos)
    return sueltos


def limpiar_salida(salida: Mapping[str, Any], admitidos: set[float]) -> dict[str, Any]:
    """Quita de una salida lo que no pasa la guardia, tras el reintento.

    Args:
        salida: el JSON del modelo.
        admitidos: números de ``numeros_admitidos``.

    Returns:
        La salida sin texto si el texto falla y sin los supuestos que fallan.
    """
    limpia = dict(salida)
    if numeros_sueltos(salida["texto"], admitidos):
        limpia["texto"] = ""
    limpia["supuestos"] = [s for s in salida["supuestos"] if not numeros_sueltos(s, admitidos)]
    return limpia


def detectar_idioma(pregunta: str) -> str | None:
    """Detecta el idioma de una pregunta sin modelo.

    Args:
        pregunta: lo que escribió la persona.

    Returns:
        ``es`` o ``en``; None si no hay señal clara.
    """
    texto = pregunta.casefold()
    if PATRON_ESPANOL.search(texto):
        return "es"
    palabras = PATRON_PALABRA.findall(texto)
    puntajes = {idioma: sum(p in lista for p in palabras) for idioma, lista in PALABRAS.items()}
    if puntajes["es"] == puntajes["en"]:
        return None
    return max(puntajes, key=puntajes.__getitem__)


def mensaje_idioma(idioma: str) -> str:
    """Arma el aviso para una respuesta en un idioma distinto al de la pregunta.

    Args:
        idioma: el idioma detectado de la pregunta.

    Returns:
        El texto del aviso, que va como mensaje de sistema al final de la conversación.
    """
    nombre = {"es": "español", "en": "inglés"}[idioma]
    return (
        f"La última pregunta está escrita en {nombre}: repite el JSON de la respuesta final con "
        f"idioma {idioma} y con texto y supuestos en {nombre}; no vuelvas a consultar."
    )


def mensaje_sin_citas() -> str:
    """Arma el aviso para una respuesta de tipo cifra que no cita ninguna consulta válida.

    Returns:
        El texto del aviso, que va como mensaje de sistema al final de la conversación.
    """
    return (
        "Tu respuesta final es de tipo cifra y no cita ninguna consulta que haya corrido. Llama a "
        "consultar_metrica o a estado_del_dato y cita su id_consulta en la respuesta final."
    )


def mensaje_reintento(sueltos: Sequence[str]) -> str:
    """Arma el aviso del reintento, que va como mensaje de sistema al final de la conversación.

    Args:
        sueltos: números que no pasaron la guardia.

    Returns:
        El texto del aviso.
    """
    return (
        "Tu respuesta final escribe números que no salen de las consultas citadas: "
        f"{', '.join(sueltos)}. El código pone las cifras. Repite el JSON de la respuesta final "
        "sin esos números; no vuelvas a consultar."
    )
