"""Registra en ``datos/ctrl.duckdb`` cada corrida, turno, llamada a la API y consulta al dato.

Entradas  : lo que deja el bucle de cada turno y lo que la evaluación sabe de la corrida.
Salidas   : las tablas ``corrida`` (una fila por corrida), ``pregunta`` (una por turno),
            ``llamada`` (una por llamada a la API, con la respuesta completa en JSON) y
            ``consulta`` (una por llamada a una herramienta), como la sección 8 de la spec.

Ejecución : lo usan ``agente/cli.py`` y ``evaluacion/correr.py``; las tablas se crean si faltan.
"""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from agente.configuracion import RAIZ

RUTA_CTRL = RAIZ / "datos" / "ctrl.duckdb"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS corrida (
    IdCorrida VARCHAR PRIMARY KEY
    , Origen VARCHAR NOT NULL
    , Modelo VARCHAR NOT NULL
    , Esfuerzo VARCHAR NOT NULL
    , VersionSdk VARCHAR NOT NULL
    , HuellaSet VARCHAR
    , HuellaPrompt VARCHAR NOT NULL
    , Inicio TIMESTAMP NOT NULL
    , Fin TIMESTAMP
    , CostoUsd DOUBLE
    , Resultado JSON
);

CREATE TABLE IF NOT EXISTS pregunta (
    IdCorrida VARCHAR NOT NULL
    , IdPregunta VARCHAR NOT NULL
    , Turno INTEGER NOT NULL
    , Texto VARCHAR NOT NULL
    , Idioma VARCHAR NOT NULL
    , Tipo VARCHAR NOT NULL
    , Llamadas INTEGER NOT NULL
    , CostoUsd DOUBLE NOT NULL
    , LatenciaMs DOUBLE NOT NULL
    , MotivoCorte VARCHAR
    , Motivos JSON
    , Respuesta JSON NOT NULL
    , PRIMARY KEY (IdCorrida, IdPregunta, Turno)
);

CREATE TABLE IF NOT EXISTS llamada (
    IdCorrida VARCHAR NOT NULL
    , IdPregunta VARCHAR NOT NULL
    , Turno INTEGER NOT NULL
    , Numero INTEGER NOT NULL
    , IdPeticion VARCHAR
    , StopReason VARCHAR
    , TokensEntrada INTEGER NOT NULL
    , TokensSalida INTEGER NOT NULL
    , TokensEscrituraCache INTEGER NOT NULL
    , TokensLecturaCache INTEGER NOT NULL
    , CostoUsd DOUBLE NOT NULL
    , LatenciaMs DOUBLE NOT NULL
    , Herramientas JSON NOT NULL
    , Respuesta JSON NOT NULL
    , PRIMARY KEY (IdCorrida, IdPregunta, Turno, Numero)
);

CREATE TABLE IF NOT EXISTS consulta (
    IdCorrida VARCHAR NOT NULL
    , IdPregunta VARCHAR NOT NULL
    , Turno INTEGER NOT NULL
    , Numero INTEGER NOT NULL
    , Herramienta VARCHAR NOT NULL
    , Entrada JSON NOT NULL
    , IdConsulta VARCHAR
    , Metrica VARCHAR
    , SqlEjecutado VARCHAR
    , Parametros JSON
    , Filas INTEGER
    , FilasTotales INTEGER
    , DuracionMs DOUBLE NOT NULL
    , Error VARCHAR
    , PRIMARY KEY (IdCorrida, IdPregunta, Turno, Numero)
);
"""


@dataclass(frozen=True)
class Llamada:
    """Una llamada a la API dentro de un turno.

    Attributes:
        id_peticion: ``request_id`` de la API, para rastrearla con soporte.
        stop_reason: motivo de fin que devolvió la API.
        tokens_entrada: entrada sin caché.
        tokens_salida: salida, con el pensamiento.
        tokens_escritura_cache: entrada escrita en caché.
        tokens_lectura_cache: entrada leída de caché.
        costo_usd: costo calculado con el precio fechado.
        latencia_ms: tiempo de la llamada.
        herramientas: nombres de las herramientas que pidió el modelo.
        respuesta: la respuesta completa en JSON, para la regresión grabada de T5.
    """

    id_peticion: str | None
    stop_reason: str | None
    tokens_entrada: int
    tokens_salida: int
    tokens_escritura_cache: int
    tokens_lectura_cache: int
    costo_usd: float
    latencia_ms: float
    herramientas: tuple[str, ...]
    respuesta: str


@dataclass(frozen=True)
class Intento:
    """Una llamada a una herramienta, haya corrido o no una consulta.

    Attributes:
        herramienta: nombre de la herramienta.
        entrada: argumentos del modelo en JSON.
        id_consulta: identificador de la consulta, si corrió.
        metrica: métrica pedida, si la hay.
        sql: SQL compilado, si compiló.
        parametros: parámetros del SQL en JSON.
        filas: filas entregadas al modelo.
        filas_totales: filas de la consulta completa.
        duracion_ms: tiempo de la herramienta.
        error: el error que recibió el modelo, si lo hubo.
    """

    herramienta: str
    entrada: str
    id_consulta: str | None
    metrica: str | None
    sql: str | None
    parametros: str | None
    filas: int | None
    filas_totales: int | None
    duracion_ms: float
    error: str | None


@dataclass(frozen=True)
class TurnoRegistrado:
    """Lo que queda de un turno: su respuesta, su costo y lo que pasó adentro.

    Attributes:
        texto: la pregunta de la persona.
        idioma: idioma de la respuesta.
        tipo: tipo de la respuesta.
        costo_usd: suma de sus llamadas.
        latencia_ms: tiempo del turno.
        motivo_corte: por qué se cortó, si se cortó.
        respuesta: la respuesta estructurada en JSON.
        llamadas: las llamadas a la API, en orden.
        intentos: las llamadas a herramientas, en orden.
    """

    texto: str
    idioma: str
    tipo: str
    costo_usd: float
    latencia_ms: float
    motivo_corte: str | None
    respuesta: str
    llamadas: tuple[Llamada, ...]
    intentos: tuple[Intento, ...]


def _ahora() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Registro:
    """La base ``ctrl``: abre una corrida y guarda sus turnos."""

    def __init__(self, ruta: Path | str = RUTA_CTRL) -> None:
        """Abre la base y crea las tablas que falten.

        Args:
            ruta: archivo DuckDB, o ``:memory:`` en las pruebas.
        """
        if isinstance(ruta, Path):
            ruta.parent.mkdir(parents=True, exist_ok=True)
        self.conexion = duckdb.connect(str(ruta))
        self.conexion.execute(ESQUEMA)

    def cerrar(self) -> None:
        """Cierra la conexión."""
        self.conexion.close()

    def abrir_corrida(
        self,
        origen: str,
        modelo: str,
        esfuerzo: str,
        version_sdk: str,
        huella_prompt: str,
        huella_set: str | None = None,
    ) -> str:
        """Registra el inicio de una corrida.

        Args:
            origen: ``cli`` o ``evaluacion``.
            modelo: id del modelo.
            esfuerzo: esfuerzo pedido.
            version_sdk: versión del SDK de la API.
            huella_prompt: huella de sistema, herramientas y formato.
            huella_set: huella del set congelado, en una evaluación.

        Returns:
            El identificador de la corrida.
        """
        id_corrida = uuid.uuid4().hex
        self.conexion.execute(
            "INSERT INTO corrida (IdCorrida, Origen, Modelo, Esfuerzo, VersionSdk, HuellaSet, "
            "HuellaPrompt, Inicio) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                id_corrida,
                origen,
                modelo,
                esfuerzo,
                version_sdk,
                huella_set,
                huella_prompt,
                _ahora(),
            ],
        )
        return id_corrida

    def cerrar_corrida(self, id_corrida: str, costo_usd: float, resultado: str | None) -> None:
        """Registra el fin de una corrida.

        Args:
            id_corrida: la corrida.
            costo_usd: costo total.
            resultado: resumen por grupo en JSON, en una evaluación.
        """
        self.conexion.execute(
            "UPDATE corrida SET Fin = ?, CostoUsd = ?, Resultado = ? WHERE IdCorrida = ?",
            [_ahora(), costo_usd, resultado, id_corrida],
        )

    def registrar_turno(
        self,
        id_corrida: str,
        id_pregunta: str,
        turno: int,
        registrado: TurnoRegistrado,
        motivos: Sequence[str] | None = None,
    ) -> None:
        """Guarda un turno con sus llamadas y sus consultas.

        Args:
            id_corrida: la corrida.
            id_pregunta: id del set, o el número de conversación en la CLI.
            turno: número de turno, desde 1.
            registrado: lo que dejó el turno.
            motivos: motivos de falla del calificador, en una evaluación.
        """
        clave = [id_corrida, id_pregunta, turno]
        motivos_json = None if motivos is None else _lista_json(motivos)
        self.conexion.execute(
            "INSERT INTO pregunta VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                *clave,
                registrado.texto,
                registrado.idioma,
                registrado.tipo,
                len(registrado.llamadas),
                registrado.costo_usd,
                registrado.latencia_ms,
                registrado.motivo_corte,
                motivos_json,
                registrado.respuesta,
            ],
        )
        for numero, llamada in enumerate(registrado.llamadas, 1):
            self.conexion.execute(
                "INSERT INTO llamada VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    *clave,
                    numero,
                    llamada.id_peticion,
                    llamada.stop_reason,
                    llamada.tokens_entrada,
                    llamada.tokens_salida,
                    llamada.tokens_escritura_cache,
                    llamada.tokens_lectura_cache,
                    llamada.costo_usd,
                    llamada.latencia_ms,
                    _lista_json(llamada.herramientas),
                    llamada.respuesta,
                ],
            )
        for numero, intento in enumerate(registrado.intentos, 1):
            self.conexion.execute(
                "INSERT INTO consulta VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    *clave,
                    numero,
                    intento.herramienta,
                    intento.entrada,
                    intento.id_consulta,
                    intento.metrica,
                    intento.sql,
                    intento.parametros,
                    intento.filas,
                    intento.filas_totales,
                    intento.duracion_ms,
                    intento.error,
                ],
            )


def _lista_json(valores: Sequence[str]) -> str:
    return json.dumps(list(valores), ensure_ascii=False)
