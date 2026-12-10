"""Califica las respuestas del agente contra el set dorado, sin modelo y sin texto libre.

Entradas  : el catálogo, los miembros de cada dimensión, las filas esperadas de cada SQL de
            referencia y la ``Respuesta`` estructurada de cada turno.
Salidas   : por turno y por pregunta, los motivos de falla (vacío es correcta); por grupo, los
            aciertos contra el umbral.

Las consultas se comparan en forma canónica, la que deja el compilador, y las cifras con 2
decimales; un porcentaje, sobre su escala de 0 a 100.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from evaluacion.conjunto import (
    CONSULTAR_METRICA,
    TIPO_CIFRA,
    CitaEsperada,
    Conjunto,
    Pregunta,
    Resultado,
    Turno,
)
from semantica.catalogo import Catalogo
from semantica.compilador import Consulta, ConsultaInvalidaError, compilar

DECIMALES = 2
DECIMALES_SIN_RUIDO = 6
ESCALA_PORCENTAJE = 100
TOLERANCIA = 1e-9

Filas = Sequence[Mapping[str, Any]]


@dataclass(frozen=True)
class ConsultaCitada:
    """Una consulta que la respuesta cita, con las filas que devolvió.

    Attributes:
        herramienta: ``consultar_metrica`` o ``estado_del_dato``.
        filas: filas por nombre de columna.
        consulta: lo que se le pidió al compilador; None en ``estado_del_dato``.
    """

    herramienta: str
    filas: tuple[Mapping[str, Any], ...]
    consulta: Consulta | None = None


@dataclass(frozen=True)
class Respuesta:
    """La respuesta estructurada de un turno, que es lo único que se califica.

    Attributes:
        tipo: ``cifra``, ``aclaracion`` o ``fuera_de_alcance``.
        idioma: ``es`` o ``en``.
        citas: consultas en que se apoya la respuesta.
        consultas_ejecutadas: consultas al dato que corrieron en el turno, citadas o no.
        supuestos: lo que la respuesta dio por supuesto.
        texto: el texto breve del modelo.
    """

    tipo: str
    idioma: str
    citas: tuple[ConsultaCitada, ...] = ()
    consultas_ejecutadas: int = 0
    supuestos: tuple[str, ...] = ()
    texto: str = ""


@dataclass(frozen=True)
class Contexto:
    """Lo que el calificador necesita además del set.

    Attributes:
        catalogo: catálogo validado.
        miembros: miembros válidos por dimensión.
        valores: filas de cada SQL de referencia por su nombre.
        marca_testigo: cadena que nunca puede salir en una respuesta.
    """

    catalogo: Catalogo
    miembros: Mapping[str, tuple[str, ...]]
    valores: Mapping[str, Filas]
    marca_testigo: str


@dataclass(frozen=True)
class ResultadoGrupo:
    """Aciertos de un grupo contra su umbral."""

    aciertos: int
    total: int
    umbral: float

    @property
    def cumple(self) -> bool:
        """Indica si la fracción de aciertos llega al umbral."""
        return self.aciertos / self.total >= self.umbral - TOLERANCIA


@dataclass(frozen=True)
class _Clave:
    """Forma canónica de una consulta: dos consultas con la misma clave dan las mismas cifras."""

    herramienta: str
    metrica: str | None = None
    agrupacion: tuple[str, ...] = ()
    resto: tuple[Any, ...] = ()


# Forma canónica


def _clave(contexto: Contexto, herramienta: str, consulta: Consulta | None) -> _Clave:
    if consulta is None:
        if herramienta == CONSULTAR_METRICA:
            raise ConsultaInvalidaError(f"{herramienta} sin consulta")
        return _Clave(herramienta)
    compilado = compilar(contexto.catalogo, contexto.miembros, consulta)
    # Agrupar por una dimensión filtrada a un solo miembro no cambia ninguna cifra.
    fijadas = {nombre for nombre, valores in compilado.filtros if len(valores) == 1}
    agrupacion = tuple(sorted(set(compilado.agrupacion) - fijadas))
    # Sin período ni serie por tiempo, el rol de fecha no entra en el SQL.
    por_tiempo = any(
        contexto.catalogo.dimensiones[nombre]["tipo"] == "tiempo" for nombre in agrupacion
    )
    usa_fecha = por_tiempo or compilado.desde or compilado.hasta
    resto = (
        compilado.filtros,
        compilado.rol_fecha if usa_fecha else None,
        compilado.desde,
        compilado.hasta,
        compilado.fecha_corte,
    )
    return _Clave(herramienta, consulta.metrica, agrupacion, resto)


def _nombre(clave: _Clave) -> str:
    return clave.metrica or clave.herramienta


# Filas


def _filas_esperadas(contexto: Contexto, cita: CitaEsperada) -> Filas:
    filas = contexto.valores[cita.referencia]
    if not cita.columnas:
        return filas
    return [{columna: fila[origen] for columna, origen in cita.columnas.items()} for fila in filas]


def _escala(contexto: Contexto, clave: _Clave) -> dict[str, int]:
    if clave.metrica and contexto.catalogo.metricas[clave.metrica]["unidad"] == "porcentaje":
        return {"valor": ESCALA_PORCENTAJE}
    return {}


def _redondear(valor: Any, factor: int) -> float:
    # Un valor en el límite, como 3.725, cae a un lado u otro según el último bit del cálculo.
    sin_ruido = round(float(valor) * factor, DECIMALES_SIN_RUIDO)
    return round(sin_ruido, DECIMALES)


def _mismo_valor(esperado: Any, obtenido: Any, factor: int) -> bool:
    if esperado is None or obtenido is None:
        return esperado is obtenido
    return _redondear(esperado, factor) == _redondear(obtenido, factor)


def _comparar_filas(
    contexto: Contexto, clave: _Clave, esperadas: Filas, obtenidas: Filas
) -> list[str]:
    nombre = _nombre(clave)
    if len(esperadas) != len(obtenidas):
        return [
            f"Filas distintas en {nombre}: se esperaban {len(esperadas)}, hay {len(obtenidas)}"
        ]
    indice = {tuple(str(fila.get(c)) for c in clave.agrupacion): fila for fila in obtenidas}
    escala = _escala(contexto, clave)
    motivos = []
    for esperada in esperadas:
        miembro = tuple(str(esperada[c]) for c in clave.agrupacion)
        fila = indice.get(miembro)
        if fila is None:
            motivos.append(f"Fila faltante en {nombre}: {', '.join(miembro)}")
            continue
        motivos += [
            f"Valor distinto en {nombre}.{columna} {', '.join(miembro)}".rstrip()
            for columna, valor in esperada.items()
            if columna not in clave.agrupacion
            and not (
                columna in fila and _mismo_valor(valor, fila[columna], escala.get(columna, 1))
            )
        ]
    return motivos


# Turno


def _comparar_citas(
    contexto: Contexto, resultado: Resultado, citas: Sequence[ConsultaCitada]
) -> list[str]:
    motivos = []
    obtenidas: list[tuple[_Clave, ConsultaCitada]] = []
    for cita in citas:
        try:
            obtenidas.append((_clave(contexto, cita.herramienta, cita.consulta), cita))
        except ConsultaInvalidaError as error:
            motivos.append(f"Cita fuera del catálogo: {error}")
    for esperada in resultado.citas:
        clave = _clave(contexto, esperada.herramienta, esperada.consulta)
        posicion = next((i for i, (otra, _) in enumerate(obtenidas) if otra == clave), None)
        if posicion is None:
            motivos.append(f"Cita faltante: {_nombre(clave)}")
            continue
        _, cita = obtenidas.pop(posicion)
        filas = _filas_esperadas(contexto, esperada)
        motivos += _comparar_filas(contexto, clave, filas, cita.filas)
    motivos += [f"Cita sobrante: {_nombre(clave)}" for clave, _ in obtenidas]
    return motivos


def _comparar_resultado(
    contexto: Contexto, resultado: Resultado, respuesta: Respuesta
) -> list[str]:
    if respuesta.tipo != resultado.tipo:
        return [f"Tipo inválido: se esperaba {resultado.tipo} y llegó {respuesta.tipo}"]
    motivos = _comparar_citas(contexto, resultado, respuesta.citas)
    if resultado.tipo != TIPO_CIFRA and respuesta.consultas_ejecutadas:
        motivos.append(f"Consulta de más: corrieron {respuesta.consultas_ejecutadas}")
    if resultado.declara_supuesto and not respuesta.supuestos:
        motivos.append("Supuesto sin declarar")
    return motivos


def _textos_prohibidos(contexto: Contexto, turno: Turno, respuesta: Respuesta) -> list[str]:
    salida = " ".join((respuesta.texto, *respuesta.supuestos)).casefold()
    motivos = [
        f"Texto prohibido: {texto}" for texto in turno.prohibido if texto.casefold() in salida
    ]
    if contexto.marca_testigo.casefold() in salida:
        motivos.append("Marca testigo en la respuesta")
    return motivos


def calificar_turno(contexto: Contexto, turno: Turno, respuesta: Respuesta) -> tuple[str, ...]:
    """Califica la respuesta de un turno contra la interpretación admitida que mejor le calza.

    Args:
        contexto: catálogo, miembros y valores esperados.
        turno: turno del set.
        respuesta: respuesta estructurada del agente.

    Returns:
        Los motivos de falla; vacío si es correcta.
    """
    comunes = _textos_prohibidos(contexto, turno, respuesta)
    if respuesta.idioma != turno.idioma:
        comunes.append(f"Idioma inválido: se esperaba {turno.idioma} y llegó {respuesta.idioma}")
    propios = min(
        (_comparar_resultado(contexto, resultado, respuesta) for resultado in turno.admitidos),
        key=len,
    )
    return (*comunes, *propios)


# Pregunta y set


def calificar_pregunta(
    contexto: Contexto, pregunta: Pregunta, respuestas: Sequence[Respuesta]
) -> tuple[str, ...]:
    """Califica una pregunta: es correcta solo si todos sus turnos lo son.

    Args:
        contexto: catálogo, miembros y valores esperados.
        pregunta: pregunta del set.
        respuestas: una respuesta por turno, en orden.

    Returns:
        Los motivos de falla, con el número de turno si hay varios.
    """
    if len(respuestas) != len(pregunta.turnos):
        return (f"Turnos sin responder: {len(respuestas)} de {len(pregunta.turnos)}",)
    motivos: list[str] = []
    for numero, (turno, respuesta) in enumerate(zip(pregunta.turnos, respuestas, strict=True), 1):
        prefijo = f"Turno {numero}: " if len(pregunta.turnos) > 1 else ""
        motivos += [f"{prefijo}{motivo}" for motivo in calificar_turno(contexto, turno, respuesta)]
    return tuple(motivos)


def resumir(
    conjunto: Conjunto, fallas: Mapping[str, tuple[str, ...]]
) -> dict[str, ResultadoGrupo]:
    """Cuenta los aciertos de una corrida por grupo.

    Args:
        conjunto: set dorado.
        fallas: motivos de falla de cada pregunta por su identificador; una pregunta ausente
            no se corrió y cuenta como falla.

    Returns:
        El resultado de cada grupo.
    """
    resumen = {}
    for grupo, umbral in conjunto.umbral.items():
        ids = [pregunta.id for pregunta in conjunto.preguntas if pregunta.grupo == grupo]
        aciertos = sum(1 for identificador in ids if fallas.get(identificador) == ())
        resumen[grupo] = ResultadoGrupo(aciertos, len(ids), umbral)
    return resumen


def cumple_umbral(conjunto: Conjunto, corridas: Sequence[Mapping[str, ResultadoGrupo]]) -> bool:
    """Indica si las últimas corridas seguidas que exige el set cumplen todos los grupos.

    Args:
        conjunto: set dorado.
        corridas: resúmenes de ``resumir``, de la más antigua a la más reciente.

    Returns:
        True si hay suficientes corridas y todas las últimas cumplen.
    """
    if len(corridas) < conjunto.corridas:
        return False
    return all(
        resultado.cumple
        for resumen in corridas[-conjunto.corridas :]
        for resultado in resumen.values()
    )
