"""Declara y ejecuta las 4 herramientas del agente sobre el catálogo y el producto gold.

Entradas  : ``DatosAgente`` de ``agente/arranque.py`` y el tope de filas de la configuración; la
            entrada de cada herramienta, ya validada por el esquema ``strict`` de la API.
Salidas   : las definiciones de las herramientas para la API, con los valores cerrados tomados del
            catálogo, y por cada llamada una ``Ejecucion``: el JSON que lee el modelo y, si corrió
            una consulta, la ``ConsultaHecha`` que la respuesta puede citar.
"""

import difflib
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from agente.arranque import DatosAgente, cifras_distintas
from evaluacion.calificador import ConsultaCitada
from evaluacion.conjunto import CONSULTAR_METRICA, ESTADO_DEL_DATO
from semantica.compilador import (
    ORDEN_NATURAL,
    ORDENES,
    Consulta,
    ConsultaInvalidaError,
    SqlCompilado,
    compilar,
    compilar_cifras,
)

LISTAR_METRICAS = "listar_metricas"
BUSCAR_VALOR_DIMENSION = "buscar_valor_dimension"
MAXIMO_CANDIDATOS = 10
SIMILITUD_MINIMA = 0.6
PREFIJO_CONSULTA = "c"
MILISEGUNDOS = 1000


@dataclass(frozen=True)
class ConsultaHecha:
    """Una consulta al dato que corrió y que la respuesta puede citar.

    Attributes:
        id_consulta: identificador que el modelo usa para citarla.
        herramienta: ``consultar_metrica`` o ``estado_del_dato``.
        consulta: lo que se pidió al compilador; None en ``estado_del_dato``.
        compilado: el SQL que corrió, con sus filtros canónicos, advertencias y página.
        filas: las filas que se entregaron, a lo más el tope.
        filas_totales: filas que devolvió la consulta completa.
    """

    id_consulta: str
    herramienta: str
    consulta: Consulta | None
    compilado: SqlCompilado
    filas: tuple[dict[str, Any], ...]
    filas_totales: int

    @property
    def cita(self) -> ConsultaCitada:
        """La consulta en la forma que lee el calificador."""
        return ConsultaCitada(self.herramienta, self.filas, self.consulta)


@dataclass(frozen=True)
class Ejecucion:
    """El resultado de una llamada a una herramienta.

    Attributes:
        contenido: JSON que recibe el modelo como ``tool_result``.
        es_error: si el ``tool_result`` va con ``is_error``.
        consulta: la consulta que corrió, si la hubo.
        sql: SQL que se intentó, para el registro, aunque haya fallado.
        duracion_ms: tiempo de la herramienta.
    """

    contenido: str
    es_error: bool = False
    consulta: ConsultaHecha | None = None
    sql: str | None = None
    duracion_ms: float = 0.0


def serializar(valor: Any) -> Any:
    """Convierte a JSON los tipos del dato que ``json`` no conoce.

    Args:
        valor: un ``Decimal``, una fecha u otro valor.

    Returns:
        El número o el texto ISO equivalente.

    Raises:
        TypeError: si el tipo no tiene conversión.
    """
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    raise TypeError(f"Tipo sin conversión a JSON: {type(valor).__name__}")


def a_json(contenido: Any) -> str:
    """Serializa de forma determinista, con las claves ordenadas.

    Args:
        contenido: lo que se envía al modelo.

    Returns:
        El texto JSON.
    """
    return json.dumps(contenido, ensure_ascii=False, sort_keys=True, default=serializar)


# Esquemas


def _o_nulo(esquema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [esquema, {"type": "null"}]}


def _objeto(propiedades: dict[str, Any]) -> dict[str, Any]:
    # strict exige additionalProperties false; todo campo va en required y lo opcional admite null.
    return {
        "type": "object",
        "properties": propiedades,
        "required": sorted(propiedades),
        "additionalProperties": False,
    }


def _definicion(nombre: str, descripcion: str, propiedades: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": nombre,
        "description": descripcion,
        "strict": True,
        "input_schema": _objeto(propiedades),
    }


def definir_herramientas(datos: DatosAgente, filas_por_consulta: int) -> list[dict[str, Any]]:
    """Arma las definiciones de las 4 herramientas, con los valores cerrados del catálogo.

    Args:
        datos: datos verificados del agente.
        filas_por_consulta: filas que entrega como máximo una consulta.

    Returns:
        Las definiciones, ordenadas por nombre para que el prefijo de caché no cambie.
    """
    catalogo = datos.catalogo
    metricas = list(catalogo.metricas)
    dimensiones = list(catalogo.dimensiones)
    filtrables = list(datos.miembros)
    fecha = _o_nulo({"type": "string", "format": "date"})
    definiciones = [
        _definicion(
            LISTAR_METRICAS,
            "Devuelve la definición completa de una métrica del catálogo, o de todas con null: "
            "población, dimensiones admitidas, componentes, roles de fecha y página del reporte.",
            {"metrica": _o_nulo({"type": "string", "enum": metricas})},
        ),
        _definicion(
            BUSCAR_VALOR_DIMENSION,
            "Busca los miembros reales de una dimensión que se parecen a un texto de la "
            "persona, por ejemplo «grupo 70» o «crítica». Úsala antes de filtrar por un miembro "
            "que no aparece literal en el catálogo. No consulta el dato.",
            {"dimension": {"type": "string", "enum": filtrables}, "texto": {"type": "string"}},
        ),
        _definicion(
            CONSULTAR_METRICA,
            "Calcula una métrica del catálogo sobre el dato y devuelve sus filas, a lo más "
            f"{filas_por_consulta}, con las filas totales. Los miembros de los filtros son "
            "nombres exactos; un miembro que no existe falla con sugerencias. Fechas en "
            "AAAA-MM-DD.",
            {
                "metrica": {"type": "string", "enum": metricas},
                "agrupacion": {"type": "array", "items": {"type": "string", "enum": dimensiones}},
                "filtros": {
                    "type": "array",
                    "items": _objeto(
                        {
                            "dimension": {"type": "string", "enum": filtrables},
                            "miembros": {"type": "array", "items": {"type": "string"}},
                        }
                    ),
                },
                "rol_fecha": _o_nulo({"type": "string", "enum": list(catalogo.roles_fecha)}),
                "desde": fecha,
                "hasta": fecha,
                "fecha_corte": fecha,
                "orden": {"type": "string", "enum": list(ORDENES)},
            },
        ),
        _definicion(
            ESTADO_DEL_DATO,
            "Devuelve la versión y la huella del producto de datos, su rango de fechas y las 9 "
            "cifras de control comparadas con el manifiesto. Es la única fuente de los eventos "
            "en RAW, los eventos en hecho_transicion y los incidentes con made_sla verdadero.",
            {},
        ),
    ]
    return sorted(definiciones, key=lambda definicion: definicion["name"])


# Búsqueda de miembros


def _normalizar(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(letra for letra in descompuesto if not unicodedata.combining(letra)).strip()


def _puntaje(buscado: str, miembro: str) -> float:
    normal = _normalizar(miembro)
    if buscado == normal:
        return 3.0
    digitos = re.findall(r"\d+", buscado)
    if digitos and digitos == re.findall(r"\d+", normal):
        return 2.5
    if buscado and (buscado in normal or normal in buscado):
        return 2.0
    similitud = difflib.SequenceMatcher(None, buscado, normal).ratio()
    return similitud if similitud >= SIMILITUD_MINIMA else 0.0


def buscar_miembros(miembros: tuple[str, ...], texto: str) -> list[str]:
    """Ordena los miembros de una dimensión por su parecido con un texto.

    Args:
        miembros: miembros válidos de la dimensión.
        texto: lo que escribió la persona.

    Returns:
        Hasta 10 miembros, del más parecido al menos parecido.
    """
    buscado = _normalizar(texto)
    puntajes = [(_puntaje(buscado, miembro), miembro) for miembro in miembros]
    elegidos = sorted((p for p in puntajes if p[0] > 0), key=lambda p: (-p[0], p[1]))
    return [miembro for _, miembro in elegidos[:MAXIMO_CANDIDATOS]]


# Ejecución


class Herramientas:
    """Las herramientas de una conversación: numeran sus consultas para que se puedan citar."""

    def __init__(self, datos: DatosAgente, filas_por_consulta: int) -> None:
        """Prepara las herramientas sobre datos ya verificados.

        Args:
            datos: datos del agente.
            filas_por_consulta: filas que se entregan como máximo por consulta.
        """
        self.datos = datos
        self.filas_por_consulta = filas_por_consulta
        self.consultas: dict[str, ConsultaHecha] = {}

    def ejecutar(self, nombre: str, entrada: dict[str, Any]) -> Ejecucion:
        """Ejecuta una herramienta y mide su duración.

        Args:
            nombre: nombre de la herramienta.
            entrada: argumentos que eligió el modelo.

        Returns:
            El resultado; una herramienta desconocida vuelve como error.
        """
        inicio = time.perf_counter()
        ejecutores = {
            LISTAR_METRICAS: self._listar_metricas,
            BUSCAR_VALOR_DIMENSION: self._buscar_valor_dimension,
            CONSULTAR_METRICA: self._consultar_metrica,
            ESTADO_DEL_DATO: self._estado_del_dato,
        }
        if nombre not in ejecutores:
            ejecucion = Ejecucion(a_json({"error": f"Herramienta inválida: {nombre}"}), True)
        else:
            ejecucion = ejecutores[nombre](entrada)
        duracion = (time.perf_counter() - inicio) * MILISEGUNDOS
        return Ejecucion(
            ejecucion.contenido, ejecucion.es_error, ejecucion.consulta, ejecucion.sql, duracion
        )

    def _listar_metricas(self, entrada: dict[str, Any]) -> Ejecucion:
        catalogo = self.datos.catalogo
        pedidas = [entrada["metrica"]] if entrada.get("metrica") else list(catalogo.metricas)
        metricas = []
        for identificador in pedidas:
            metrica = catalogo.metricas[identificador]
            metricas.append(
                {
                    "id": identificador,
                    "nombre": metrica["nombre"]["es"],
                    "definicion": metrica["definicion"]["es"],
                    "tipo": metrica["tipo"],
                    "unidad": metrica["unidad"],
                    "poblacion": catalogo.poblaciones[metrica["poblacion"]]["texto"]["es"],
                    "fecha_por_defecto": metrica["fecha_por_defecto"],
                    "roles_fecha": metrica["roles_fecha"],
                    "dimensiones": metrica["dimensiones"],
                    "componentes": {
                        nombre: metrica.get("etiquetas", {}).get(nombre, {}).get("es", "valor")
                        for nombre in metrica["componentes"]
                    },
                    "pagina": catalogo.reporte["paginas"][metrica["pagina"]],
                }
            )
        return Ejecucion(a_json({"metricas": metricas}))

    def _buscar_valor_dimension(self, entrada: dict[str, Any]) -> Ejecucion:
        dimension = entrada["dimension"]
        if dimension not in self.datos.miembros:
            return Ejecucion(a_json({"error": f"Dimensión inválida: {dimension}"}), True)
        candidatos = buscar_miembros(self.datos.miembros[dimension], entrada["texto"])
        return Ejecucion(a_json({"dimension": dimension, "candidatos": candidatos}))

    def _nuevo_id(self) -> str:
        return f"{PREFIJO_CONSULTA}{len(self.consultas) + 1}"

    def _correr(self, compilado: SqlCompilado) -> tuple[tuple[dict[str, Any], ...], int]:
        cursor = self.datos.conexion.execute(compilado.sql, list(compilado.parametros))
        columnas = [descripcion[0] for descripcion in cursor.description]
        filas = [dict(zip(columnas, fila, strict=True)) for fila in cursor.fetchall()]
        return tuple(filas[: self.filas_por_consulta]), len(filas)

    def _consultar_metrica(self, entrada: dict[str, Any]) -> Ejecucion:
        try:
            consulta = consulta_desde_entrada(entrada)
            compilado = compilar(self.datos.catalogo, self.datos.miembros, consulta)
        except ConsultaInvalidaError as error:
            return Ejecucion(a_json({"error": str(error)}), True)
        filas, totales = self._correr(compilado)
        hecha = ConsultaHecha(
            self._nuevo_id(), CONSULTAR_METRICA, consulta, compilado, filas, totales
        )
        self.consultas[hecha.id_consulta] = hecha
        contenido = {
            "id_consulta": hecha.id_consulta,
            "metrica": consulta.metrica,
            "filas": list(filas),
            "filas_totales": totales,
            "truncado": totales > len(filas),
            "agrupacion": list(compilado.agrupacion),
            "filtros": {nombre: list(valores) for nombre, valores in compilado.filtros},
            "rol_fecha": compilado.rol_fecha,
            "desde": compilado.desde,
            "hasta": compilado.hasta,
            "fecha_corte": compilado.fecha_corte,
            "advertencias": list(compilado.advertencias),
            "sql": compilado.sql,
        }
        return Ejecucion(a_json(contenido), consulta=hecha, sql=compilado.sql)

    def _estado_del_dato(self, entrada: dict[str, Any]) -> Ejecucion:
        del entrada
        datos = self.datos
        compilado = compilar_cifras(datos.catalogo)
        filas, totales = self._correr(compilado)
        hecha = ConsultaHecha(self._nuevo_id(), ESTADO_DEL_DATO, None, compilado, filas, totales)
        self.consultas[hecha.id_consulta] = hecha
        cifras = filas[0]
        distintas = set(cifras_distintas(cifras, datos.manifiesto))
        nombres = {cifra["codigo"]: cifra["nombre"]["es"] for cifra in datos.catalogo.cifras}
        contenido = {
            "id_consulta": hecha.id_consulta,
            "version": datos.producto.version,
            "huella_manifiesto": datos.producto.sha256_manifiesto,
            "primer_dia": datos.primer_dia,
            "fin_del_dato": datos.catalogo.fin_del_dato,
            "cifras": [
                {"codigo": codigo, "nombre": nombres[codigo], "cuadra": codigo not in distintas}
                for codigo in cifras
            ],
            "filas": [cifras],
        }
        return Ejecucion(a_json(contenido), consulta=hecha, sql=compilado.sql)


def consulta_desde_entrada(entrada: dict[str, Any]) -> Consulta:
    """Convierte la entrada de ``consultar_metrica`` en la consulta del compilador.

    Args:
        entrada: argumentos que eligió el modelo.

    Returns:
        La consulta, sin validar contra el catálogo.

    Raises:
        ConsultaInvalidaError: si una fecha no es ISO o una dimensión se filtra dos veces.
    """
    filtros: dict[str, tuple[str, ...]] = {}
    for filtro in entrada.get("filtros") or ():
        if filtro["dimension"] in filtros:
            raise ConsultaInvalidaError(f"Filtro repetido: {filtro['dimension']}")
        filtros[filtro["dimension"]] = tuple(filtro["miembros"])
    fechas = {}
    for campo in ("desde", "hasta", "fecha_corte"):
        texto = entrada.get(campo)
        try:
            fechas[campo] = date.fromisoformat(texto) if texto else None
        except ValueError as error:
            raise ConsultaInvalidaError(f"Fecha inválida en {campo}: {texto}") from error
    return Consulta(
        metrica=entrada["metrica"],
        agrupacion=tuple(entrada.get("agrupacion") or ()),
        filtros=filtros,
        rol_fecha=entrada.get("rol_fecha"),
        orden=entrada.get("orden") or ORDEN_NATURAL,
        **fechas,
    )
