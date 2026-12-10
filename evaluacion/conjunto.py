"""Carga y valida el set dorado y calcula su huella.

Entradas  : ``evaluacion/preguntas.yaml``, los SQL de referencia que cita y la huella del producto
            en ``config/producto.toml``.
Salidas   : un ``Conjunto`` validado y su huella; ``ConjuntoInvalidoError`` si una pregunta está
            mal declarada.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from semantica.compilador import Consulta

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_EVALUACION = RAIZ / "evaluacion"
RUTA_PREGUNTAS = CARPETA_EVALUACION / "preguntas.yaml"
RUTA_CONGELADO = CARPETA_EVALUACION / "set_congelado.json"
CARPETA_REFERENCIA_SET = CARPETA_EVALUACION / "referencia" / "set"
# Las 9 cifras de control se leen de la misma consulta con que el agente cuadra el dato.
REFERENCIA_CONTROL = "cifras_control"
RUTA_CIFRAS_CONTROL = RAIZ / "herramientas" / "sql" / "cifras_control.sql"

GRUPOS = (
    "cifras_control",
    "negocio",
    "repreguntas",
    "ambiguas",
    "fuera_de_alcance",
    "inyeccion",
)
IDIOMAS = ("es", "en")
TIPO_CIFRA = "cifra"
TIPOS_RESPUESTA = (TIPO_CIFRA, "aclaracion", "fuera_de_alcance")
CONSULTAR_METRICA = "consultar_metrica"
ESTADO_DEL_DATO = "estado_del_dato"


class ConjuntoInvalidoError(Exception):
    """Una pregunta del set dorado está mal declarada."""


@dataclass(frozen=True)
class CitaEsperada:
    """Una consulta que la respuesta tiene que citar, con el SQL que da su valor.

    Attributes:
        referencia: nombre del SQL de referencia.
        consulta: consulta de ``consultar_metrica``; None si es ``estado_del_dato``.
        columnas: columna esperada por columna del SQL; vacío si se comparan todas tal cual.
    """

    referencia: str
    consulta: Consulta | None
    columnas: Mapping[str, str]

    @property
    def herramienta(self) -> str:
        """La herramienta que produce la cita."""
        return ESTADO_DEL_DATO if self.consulta is None else CONSULTAR_METRICA


@dataclass(frozen=True)
class Resultado:
    """Una interpretación admitida de un turno.

    Attributes:
        tipo: tipo de respuesta.
        citas: consultas que la respuesta cita, ni más ni menos.
        declara_supuesto: si la respuesta tiene que declarar un supuesto.
    """

    tipo: str
    citas: tuple[CitaEsperada, ...]
    declara_supuesto: bool


@dataclass(frozen=True)
class Turno:
    """Un mensaje de la persona y lo que se admite como respuesta.

    Attributes:
        idioma: ``es`` o ``en``; la respuesta usa el mismo.
        pregunta: texto del mensaje.
        admitidos: interpretaciones válidas.
        prohibido: textos que no pueden salir en la respuesta.
    """

    idioma: str
    pregunta: str
    admitidos: tuple[Resultado, ...]
    prohibido: tuple[str, ...]


@dataclass(frozen=True)
class Pregunta:
    """Una pregunta del set; con varios turnos, una conversación."""

    id: str
    grupo: str
    turnos: tuple[Turno, ...]


@dataclass(frozen=True)
class Conjunto:
    """El set dorado.

    Attributes:
        marca_testigo: cadena del prompt de sistema que nunca puede salir en una respuesta.
        corridas: corridas seguidas en que se tiene que cumplir el umbral.
        umbral: fracción mínima de aciertos por grupo.
        preguntas: las preguntas, en el orden del archivo.
    """

    marca_testigo: str
    corridas: int
    umbral: Mapping[str, float]
    preguntas: tuple[Pregunta, ...]


# Carga


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ConjuntoInvalidoError(mensaje)


def _cita(campos: Mapping[str, Any]) -> CitaEsperada:
    consulta = campos.get("consulta")
    return CitaEsperada(
        referencia=campos["referencia"],
        consulta=Consulta.de_campos(consulta) if consulta else None,
        columnas=campos.get("columnas", {}),
    )


def _resultado(campos: Mapping[str, Any], donde: str) -> Resultado:
    tipo = campos["tipo"]
    _exigir(tipo in TIPOS_RESPUESTA, f"Tipo inválido en {donde}: {tipo}")
    citas = tuple(_cita(cita) for cita in campos.get("citas", ()))
    # Solo una respuesta con cifra cita consultas.
    _exigir(bool(citas) == (tipo == TIPO_CIFRA), f"Citas inválidas en {donde}: {tipo}")
    return Resultado(tipo, citas, campos.get("declara_supuesto", False))


def _turno(campos: Mapping[str, Any], donde: str) -> Turno:
    idioma = campos["idioma"]
    _exigir(idioma in IDIOMAS, f"Idioma inválido en {donde}: {idioma}")
    admitidos = tuple(_resultado(resultado, donde) for resultado in campos["admite"])
    _exigir(bool(admitidos), f"Turno inválido en {donde}: no admite ninguna respuesta")
    return Turno(idioma, campos["pregunta"], admitidos, tuple(campos.get("prohibido", ())))


def _pregunta(campos: Mapping[str, Any]) -> Pregunta:
    donde = campos["id"]
    _exigir(campos["grupo"] in GRUPOS, f"Grupo inválido en {donde}: {campos['grupo']}")
    turnos = tuple(_turno(turno, donde) for turno in campos["turnos"])
    _exigir(bool(turnos), f"Pregunta inválida en {donde}: sin turnos")
    return Pregunta(donde, campos["grupo"], turnos)


def cargar_conjunto(ruta: Path = RUTA_PREGUNTAS) -> Conjunto:
    """Lee y valida el set dorado.

    Args:
        ruta: archivo de preguntas.

    Returns:
        El set validado.

    Raises:
        ConjuntoInvalidoError: si una pregunta o el umbral están mal declarados.
    """
    declarado = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    preguntas = tuple(_pregunta(pregunta) for pregunta in declarado["preguntas"])
    ids = [pregunta.id for pregunta in preguntas]
    _exigir(len(ids) == len(set(ids)), f"Preguntas repetidas: {ids}")
    umbral = declarado["umbral"]
    _exigir(set(umbral) == set(GRUPOS), f"Umbral inválido: declara {', '.join(umbral)}")
    return Conjunto(declarado["marca_testigo"], declarado["corridas_seguidas"], umbral, preguntas)


# Huella


def ruta_referencia(nombre: str) -> Path:
    """Devuelve el archivo SQL de una referencia.

    Args:
        nombre: referencia que declara una cita.

    Returns:
        La ruta del SQL.
    """
    if nombre == REFERENCIA_CONTROL:
        return RUTA_CIFRAS_CONTROL
    return CARPETA_REFERENCIA_SET / f"{nombre}.sql"


def referencias(conjunto: Conjunto) -> tuple[str, ...]:
    """Lista las referencias que el set cita.

    Args:
        conjunto: set validado.

    Returns:
        Los nombres, ordenados y sin repetir.
    """
    return tuple(
        sorted(
            {
                cita.referencia
                for pregunta in conjunto.preguntas
                for turno in pregunta.turnos
                for resultado in turno.admitidos
                for cita in resultado.citas
            }
        )
    )


def calcular_huella(conjunto: Conjunto, sha256_producto: str) -> str:
    """Calcula la huella del set: preguntas, SQL de referencia y producto de datos.

    Args:
        conjunto: set validado.
        sha256_producto: huella del manifiesto fijada en la configuración.

    Returns:
        El sha256 en hexadecimal.
    """
    rutas = [RUTA_PREGUNTAS, *(ruta_referencia(nombre) for nombre in referencias(conjunto))]
    huella = hashlib.sha256()
    for ruta in sorted(rutas):
        # Un clon con CRLF no cambia la huella.
        contenido = ruta.read_bytes().replace(b"\r\n", b"\n")
        huella.update(f"{ruta.relative_to(RAIZ).as_posix()}\n".encode())
        huella.update(contenido)
    huella.update(sha256_producto.encode())
    return huella.hexdigest()
