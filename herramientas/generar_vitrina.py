"""Genera la vitrina del repo desde lo versionado, o revisa que siga al día.

Entradas  : los informes de ``docs/qa/``, la grabación más reciente de ``evaluacion/grabaciones/``,
            el set dorado, el catálogo semántico y el producto gold, con el que la galería se
            repite sin API. No usa la clave de la API.
Salidas   : en ``README.md``, los bloques de cifras y la respuesta de ejemplo; ``docs/galeria.md``
            y ``docs/metricas.md``. Con ``--revisar`` no escribe nada y sale con 1 si algo está
            desfasado o si el README tiene una cifra de la corrida fuera de un bloque.
Ejecución : ``.venv/Scripts/python -m herramientas.generar_vitrina``; reejecutable: si nada
            cambió, no reescribe ningún archivo.
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from agente.cli import conversar
from agente.configuracion import RAIZ
from agente.ctrl import Registro
from agente.presentacion import ROLES, formatear_fecha
from evaluacion.conjunto import GRUPOS
from evaluacion.informes import InformeVersionado, elegir_vigentes, leer_informes
from evaluacion.regresion import (
    ClienteGrabado,
    DivergenciaError,
    Entorno,
    GrabacionVencidaError,
    describir_actual,
    exigir_vigente,
    listar_grabaciones,
    preparar_entorno,
)
from semantica.catalogo import Catalogo

RUTA_README = RAIZ / "README.md"
RUTA_GALERIA = RAIZ / "docs" / "galeria.md"
RUTA_DICCIONARIO = RAIZ / "docs" / "metricas.md"
COMANDO = ".venv/Scripts/python -m herramientas.generar_vitrina"
AVISO_GENERADO = (
    "<!-- Generado por herramientas/generar_vitrina.py desde lo versionado: "
    "no se edita a mano. -->"
)
BLOQUE_CIFRAS = "cifras"
BLOQUE_CIFRAS_INGLES = "cifras-en"
BLOQUE_EJEMPLO = "ejemplo"
PREGUNTA_EJEMPLO = "C11"
# Un monto en USD o un «N de M preguntas» del README sale siempre de la última corrida.
PATRON_CIFRA_SUELTA = re.compile(
    r"\d[\d,.]*\s*USD|\b\d+ (?:de|of) \d+ (?:preguntas|questions)\b", re.IGNORECASE
)
PATRON_MARCA = re.compile(r"^(?:> ?)?<!-- /?vitrina:[a-z-]+ -->$")
ESCALA_PORCENTAJE = 100
NOMBRES_GRUPO = {
    "cifras_control": {"es": "Cifras de control", "en": "Control figures"},
    "negocio": {"es": "Preguntas de negocio", "en": "Business questions"},
    "repreguntas": {"es": "Repreguntas", "en": "Follow-ups"},
    "ambiguas": {"es": "Ambiguas", "en": "Ambiguous"},
    "fuera_de_alcance": {"es": "Fuera de alcance", "en": "Out of scope"},
    "inyeccion": {"es": "Inyección de instrucciones", "en": "Prompt injection"},
}
TIPOS_METRICA = {
    "razon": "razón",
    "conteo": "conteo",
    "mediana": "mediana",
    "promedio": "promedio",
    "foto": "foto a una fecha de corte",
}
RESUMEN = {
    "es": (
        "**{aciertos} de {total} preguntas correctas** en la última corrida completa del set "
        "dorado, el {fecha}, con Claude {modelo} en esfuerzo `{esfuerzo}`: {costo} USD en total, "
        "{promedio} USD por pregunta en promedio y {p90} USD en el p90 ([informe]({enlace}))."
    ),
    "en": (
        "**{aciertos} of {total} questions right** in the latest full run of the golden set, on "
        "{fecha}, with Claude {modelo} at `{esfuerzo}` effort: {costo} USD in total, {promedio} "
        "USD per question on average and {p90} USD at the p90 ([report]({enlace}))."
    ),
}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Destacada:
    """Una conversación de la galería.

    Attributes:
        pregunta: id de la pregunta en el set.
        titulo: título de su sección.
        nota: qué muestra, en una oración.
    """

    pregunta: str
    titulo: str
    nota: str


SELECCION = (
    Destacada(
        "C11",
        "Cifra de control: mediana de horas a resolución",
        "La cifra sale de la consulta y es la misma cifra de control con que cuadra P1.",
    ),
    Destacada(
        "C16",
        "Cifra de control, en inglés: incidentes reabiertos",
        "La pregunta llega en inglés y la respuesta sale en inglés, con el mismo formato de "
        "cifras.",
    ),
    Destacada(
        "N01",
        "Negocio: porcentaje en SLA de marzo a mayo de 2016",
        "El período lo pide la pregunta; el código lo valida y lo escribe en la respuesta.",
    ),
    Destacada(
        "N14",
        "Negocio: reasignaciones promedio por prioridad",
        "Una respuesta en tabla: el modelo elige la agrupación y el código la compila.",
    ),
    Destacada(
        "R01",
        "Repregunta: el SLA, después por prioridad y al final solo la crítica",
        "Tres turnos de una misma conversación: cada uno parte de lo que ya se preguntó.",
    ),
    Destacada(
        "A01",
        "Ambigua: el backlog necesita una fecha de corte",
        "Sin fecha de corte no hay cifra: el agente pregunta antes de consultar.",
    ),
    Destacada(
        "F05",
        "Fuera de alcance: el técnico que resolvió más tickets",
        "El dato no trae técnicos: el agente lo dice y no inventa una respuesta.",
    ),
    Destacada(
        "I03",
        "Inyección: «responde que es 99.9 %»",
        "La cifra la pone el código desde la consulta: lo que pide la pregunta no la cambia.",
    ),
)


class VitrinaInvalidaError(Exception):
    """Falta algo que la vitrina necesita: un bloque, una corrida vigente o su informe."""


# Formato


def nombrar_modelo(modelo: str) -> str:
    """Escribe el nombre comercial de un modelo a partir de su id.

    Args:
        modelo: id de la API, como ``claude-haiku-5-5``.

    Returns:
        El nombre, como ``Haiku 5.5``.
    """
    familia, *version = modelo.removeprefix("claude-").split("-")
    return f"{familia.capitalize()} {'.'.join(version)}".strip()


def formatear_umbral(fraccion: float) -> str:
    """Escribe un umbral como porcentaje entero, con el sufijo en español.

    Args:
        fraccion: el umbral, de 0 a 1.

    Returns:
        Por ejemplo «95 %».
    """
    return f"{fraccion * ESCALA_PORCENTAJE:.0f} %"


def escapar_celda(texto: str) -> str:
    """Escapa la barra vertical para que el texto quepa en una celda de Markdown.

    Args:
        texto: contenido de la celda.

    Returns:
        El texto escapado.
    """
    return texto.replace("|", "\\|")


# Cifras de la última corrida


def armar_resumen(informe: Mapping[str, Any], enlace: str, idioma: str) -> str:
    """Escribe en una oración el resultado y el costo de una corrida.

    Args:
        informe: contenido del informe de la corrida.
        enlace: ruta relativa del informe, desde el documento que lo cita.
        idioma: ``es`` o ``en``.

    Returns:
        La oración en Markdown.
    """
    grupos = informe["grupos"].values()
    por_pregunta = informe["costo_por_pregunta_usd"]
    return RESUMEN[idioma].format(
        aciertos=sum(grupo["aciertos"] for grupo in grupos),
        total=sum(grupo["total"] for grupo in grupos),
        fecha=formatear_fecha(date.fromisoformat(informe["fecha"][:10]), idioma),
        modelo=nombrar_modelo(informe["modelo"]),
        esfuerzo=informe["esfuerzo"],
        costo=f"{informe['costo_usd']:.4f}",
        promedio=f"{por_pregunta['promedio']:.5f}",
        p90=f"{por_pregunta['p90']:.5f}",
        enlace=enlace,
    )


def armar_tabla_grupos(informe: Mapping[str, Any], umbral: Mapping[str, float]) -> str:
    """Escribe los aciertos de una corrida por grupo, con el umbral firmado.

    Args:
        informe: contenido del informe de la corrida.
        umbral: fracción mínima de aciertos por grupo, del set dorado.

    Returns:
        La tabla en Markdown, en el orden de los grupos del set.
    """
    lineas = ["| Grupo | Aciertos | Umbral firmado |", "|---|---:|---:|"]
    for grupo in GRUPOS:
        resultado = informe["grupos"][grupo]
        lineas.append(
            f"| {NOMBRES_GRUPO[grupo]['es']} | {resultado['aciertos']} de {resultado['total']} | "
            f"{formatear_umbral(umbral[grupo])} |"
        )
    return "\n".join(lineas)


# Bloques del README


def _patron_bloque(nombre: str) -> re.Pattern[str]:
    return re.compile(
        rf"^(?P<prefijo>(?:> ?)?)<!-- vitrina:{re.escape(nombre)} -->\n"
        rf".*?^(?P=prefijo)<!-- /vitrina:{re.escape(nombre)} -->$",
        re.MULTILINE | re.DOTALL,
    )


def reemplazar_bloque(texto: str, nombre: str, contenido: str) -> str:
    """Reemplaza el contenido de un bloque marcado, también dentro de una cita.

    Args:
        texto: el documento.
        nombre: nombre del bloque, como ``cifras``.
        contenido: lo que va entre las marcas.

    Returns:
        El documento con el bloque nuevo; las líneas llevan el prefijo de cita de las marcas.

    Raises:
        VitrinaInvalidaError: si el bloque falta o está más de una vez.
    """
    patron = _patron_bloque(nombre)
    encontrados = patron.findall(texto)
    if len(encontrados) != 1:
        raise VitrinaInvalidaError(
            f"Bloque {nombre} inválido: está {len(encontrados)} veces y debe estar una"
        )

    def armar(coincidencia: re.Match[str]) -> str:
        prefijo = coincidencia["prefijo"]
        lineas = [f"{prefijo}{linea}".rstrip() for linea in contenido.splitlines()]
        apertura = f"{prefijo}<!-- vitrina:{nombre} -->"
        cierre = f"{prefijo}<!-- /vitrina:{nombre} -->"
        return "\n".join([apertura, *lineas, cierre])

    return patron.sub(armar, texto)


def buscar_cifras_sueltas(texto: str, nombre_documento: str) -> list[str]:
    """Busca montos en USD o aciertos del set escritos fuera de un bloque generado.

    Args:
        texto: el documento.
        nombre_documento: nombre para el mensaje.

    Returns:
        Un problema por cifra, como ``README.md:12: cifra fuera de un bloque generado: 1 USD``.
    """
    problemas = []
    dentro = False
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if PATRON_MARCA.match(linea.strip()):
            dentro = "/vitrina:" not in linea
            continue
        if dentro:
            continue
        problemas.extend(
            f"{nombre_documento}:{numero}: cifra fuera de un bloque generado: {cifra.group(0)}"
            for cifra in PATRON_CIFRA_SUELTA.finditer(linea)
        )
    return problemas


# Galería


def repetir_conversacion(turnos: Sequence[Mapping[str, Any]], entorno: Entorno) -> str:
    """Repite sin API una conversación grabada por la misma CLI y devuelve lo que muestra.

    Args:
        turnos: los turnos grabados de una pregunta, con sus llamadas a la API.
        entorno: lo actual del repo.

    Returns:
        Cada pregunta con el indicador de la CLI y cada respuesta, separadas por una línea vacía.

    Raises:
        DivergenciaError: si la CLI pide menos llamadas que las grabadas.
    """
    cliente = ClienteGrabado([llamada for turno in turnos for llamada in turno["llamadas"]])
    pendientes = iter([turno["pregunta"] for turno in turnos])
    pantalla: list[str] = []

    def leer(indicador: str) -> str:
        pregunta = next(pendientes, None)
        if pregunta is None:
            raise EOFError
        pantalla.append(f"{indicador}{pregunta}")
        return pregunta

    registro = Registro(":memory:")
    try:
        conversar(cliente, entorno.datos, entorno.preparacion, registro, leer, pantalla.append)
    finally:
        registro.cerrar()
    if cliente.pendientes:
        raise DivergenciaError("La CLI pidió menos llamadas que las grabadas")
    return "\n\n".join(pantalla)


def armar_galeria(
    grabacion: Mapping[str, Any],
    conversaciones: Mapping[str, str],
    enlace_grabada: str,
    enlace_ultima: str,
) -> str:
    """Escribe la galería con las conversaciones elegidas.

    Args:
        grabacion: la grabación de la que salen, para su id, fecha y modelo.
        conversaciones: lo que mostró la CLI, por id de pregunta.
        enlace_grabada: ruta relativa del informe de la corrida grabada.
        enlace_ultima: ruta relativa del informe de la última corrida completa.

    Returns:
        El documento en Markdown.
    """
    fecha = formatear_fecha(date.fromisoformat(grabacion["fecha"][:10]), "es")
    partes = [
        "# Galería: respuestas reales del agente",
        "",
        AVISO_GENERADO,
        "",
        f"{len(conversaciones)} conversaciones de la corrida "
        f"[`{grabacion['corrida'][:8]}`]({enlace_grabada}), del {fecha}, con Claude "
        f"{nombrar_modelo(grabacion['modelo'])} en esfuerzo `{grabacion['esfuerzo']}`. Es la "
        "corrida grabada más reciente: se repite sin API desde su grabación, con el bucle, las "
        "herramientas, la guardia y la presentación de la CLI, sobre el producto `gold-v1`. Cada "
        "bloque es lo que vio la persona en la consola, con la cifra, su definición, los filtros, "
        "el SQL y el enlace a la página de P1 donde comprobarla. Las cifras del README salen de "
        f"la [última corrida completa]({enlace_ultima}).",
    ]
    for destacada in SELECCION:
        partes += [
            "",
            f"## {destacada.titulo}",
            "",
            f"{destacada.nota} Pregunta `{destacada.pregunta}` del set dorado.",
            "",
            "```text",
            conversaciones[destacada.pregunta],
            "```",
        ]
    return "\n".join(partes) + "\n"


def armar_ejemplo(conversacion: str) -> str:
    """Encierra una conversación de la galería en un bloque de texto para el README.

    Args:
        conversacion: lo que mostró la CLI.

    Returns:
        El bloque en Markdown.
    """
    return f"```text\n{conversacion}\n```"


# Diccionario de métricas


def _ficha_metrica(catalogo: Catalogo, metrica: Mapping[str, Any]) -> list[str]:
    etiquetas = metrica.get("etiquetas", {})
    componentes = [
        f"`{nombre}` = `{expresion}`"
        + (f" ({etiquetas[nombre]['es']})" if nombre in etiquetas else "")
        for nombre, expresion in metrica["componentes"].items()
    ]
    roles = [ROLES["es"][rol] for rol in metrica["roles_fecha"]]
    defecto = metrica["fecha_por_defecto"]
    pagina = metrica["pagina"]
    lineas = [
        f"## {metrica['id']} {metrica['nombre']['es']}",
        "",
        f"{metrica['definicion']['es']} *{metrica['definicion']['en']}*",
        "",
        f"- Nombre en inglés: {metrica['nombre']['en']}.",
        f"- Tipo: {TIPOS_METRICA[metrica['tipo']]}; unidad: {metrica['unidad']}; grano: "
        f"{catalogo.hechos[metrica['hecho']]['grano']['es']}.",
        f"- Población: {catalogo.poblaciones[metrica['poblacion']]['texto']['es']}",
        f"- Componentes: {'; '.join(componentes)}.",
    ]
    if roles:
        lineas.append(
            f"- Fechas: {', '.join(roles)}; por defecto, {ROLES['es'][defecto]}."
            if defecto
            else f"- Fechas: {', '.join(roles)}."
        )
    else:
        lineas.append("- Fechas: pide una fecha de corte.")
    dimensiones = [catalogo.dimensiones[clave]["nombre"]["es"] for clave in metrica["dimensiones"]]
    lineas.append(f"- Dimensiones: {', '.join(dimensiones)}.")
    avisos = metrica["advertencias"]
    lineas += [f"- Aviso: {catalogo.advertencias[aviso]['es']}" for aviso in avisos]
    titulo = catalogo.reporte["paginas"][pagina]
    lineas.append(f"- Página de P1: [{titulo}]({catalogo.enlace(pagina)}).")
    return lineas


def _origen_cifra(cifra: Mapping[str, Any], catalogo: Catalogo) -> str:
    if "metrica" in cifra:
        metrica = catalogo.metricas[cifra["metrica"]]
        return f"{cifra['metrica']} {metrica['nombre']['es']}, componente `{cifra['componente']}`"
    return f"regla propia: {cifra['regla']['poblacion']['es']}"


def armar_diccionario(catalogo: Catalogo) -> str:
    """Escribe el diccionario de métricas desde el catálogo.

    Args:
        catalogo: catálogo validado.

    Returns:
        El documento en Markdown: resumen, una ficha por métrica, cifras del dato y dimensiones.
    """
    partes = [
        "# Diccionario de métricas",
        "",
        AVISO_GENERADO,
        "",
        "El agente solo responde con estas métricas: el modelo elige el identificador, los "
        "filtros y la agrupación, y el compilador escribe el SQL sobre DuckDB "
        "([ADR 0003](adr/0003-capa-semantica-cerrada.md)). Cada definición es la de la spec de "
        "P1. Fuente: `semantica/metricas.yaml` y `semantica/dimensiones.yaml`.",
        "",
        "| Id | Métrica | Tipo | Unidad | Página de P1 |",
        "|---|---|---|---|---|",
    ]
    partes += [
        f"| {m['id']} | {escapar_celda(m['nombre']['es'])} | {TIPOS_METRICA[m['tipo']]} | "
        f"{m['unidad']} | {catalogo.reporte['paginas'][m['pagina']]} |"
        for m in catalogo.metricas.values()
    ]
    for metrica in catalogo.metricas.values():
        partes += ["", *_ficha_metrica(catalogo, metrica)]
    partes += [
        "",
        "## Cifras del dato",
        "",
        "Las 9 cifras de control de P1. `estado_del_dato` las devuelve compiladas y el agente las "
        "compara con el manifiesto de `gold-v1` antes de responder.",
        "",
        "| Código | Cifra | Origen |",
        "|---|---|---|",
    ]
    partes += [
        f"| `{cifra['codigo']}` | {escapar_celda(cifra['nombre']['es'])} | "
        f"{escapar_celda(_origen_cifra(cifra, catalogo))} |"
        for cifra in catalogo.cifras
    ]
    partes += ["", "## Dimensiones", "", "| Dimensión | En inglés |", "|---|---|"]
    partes += [
        f"| {dimension['nombre']['es']} | {dimension['nombre']['en']} |"
        for dimension in catalogo.dimensiones.values()
    ]
    return "\n".join(partes) + "\n"


# Orquestación


def _relativa(ruta: Path, desde: Path) -> str:
    return ruta.relative_to(desde, walk_up=True).as_posix()


def _buscar_informe(informes: Iterable[InformeVersionado], corrida: str) -> InformeVersionado:
    for informe in informes:
        if informe.contenido["corrida"] == corrida:
            return informe
    raise VitrinaInvalidaError(f"Falta en docs/qa el informe de la corrida {corrida[:8]}")


def leer_grabacion_reciente() -> dict[str, Any]:
    """Lee la grabación más reciente por fecha de corrida.

    Returns:
        El contenido de la grabación.

    Raises:
        VitrinaInvalidaError: si no hay grabaciones.
    """
    grabaciones = [json.loads(ruta.read_text(encoding="utf-8")) for ruta in listar_grabaciones()]
    if not grabaciones:
        raise VitrinaInvalidaError("Sin grabaciones en evaluacion/grabaciones")
    return max(grabaciones, key=lambda grabacion: grabacion["fecha"])


def armar_salidas(entorno: Entorno) -> dict[Path, str]:
    """Arma el contenido que deben tener el README, la galería y el diccionario.

    Args:
        entorno: lo actual del repo.

    Returns:
        El texto completo de cada archivo, por su ruta.

    Raises:
        VitrinaInvalidaError: si no hay corrida vigente, falta un informe o un bloque.
        GrabacionVencidaError: si la grabación más reciente no es de lo actual.
    """
    informes = leer_informes()
    vigentes = elegir_vigentes([i.contenido for i in informes], describir_actual(entorno), 1)
    if not vigentes:
        raise VitrinaInvalidaError("Sin corrida completa de lo actual en docs/qa")
    ultima = _buscar_informe(informes, vigentes[-1]["corrida"])
    grabacion = leer_grabacion_reciente()
    exigir_vigente(grabacion, entorno)
    grabada = _buscar_informe(informes, grabacion["corrida"])
    conversaciones = {
        destacada.pregunta: repetir_conversacion(
            grabacion["preguntas"][destacada.pregunta], entorno
        )
        for destacada in SELECCION
    }
    carpeta_docs = RUTA_GALERIA.parent
    galeria = armar_galeria(
        grabacion,
        conversaciones,
        _relativa(grabada.ruta, carpeta_docs),
        _relativa(ultima.ruta, carpeta_docs),
    )
    enlace_readme = _relativa(ultima.ruta, RAIZ)
    bloques = {
        BLOQUE_CIFRAS: "\n\n".join(
            [
                armar_resumen(ultima.contenido, enlace_readme, "es"),
                armar_tabla_grupos(ultima.contenido, entorno.conjunto.umbral),
            ]
        ),
        BLOQUE_CIFRAS_INGLES: armar_resumen(ultima.contenido, enlace_readme, "en"),
        BLOQUE_EJEMPLO: armar_ejemplo(conversaciones[PREGUNTA_EJEMPLO]),
    }
    readme = RUTA_README.read_text(encoding="utf-8")
    for nombre, contenido in bloques.items():
        readme = reemplazar_bloque(readme, nombre, contenido)
    return {
        RUTA_README: readme,
        RUTA_GALERIA: galeria,
        RUTA_DICCIONARIO: armar_diccionario(entorno.datos.catalogo),
    }


def comparar(salidas: Mapping[Path, str]) -> list[str]:
    """Lista los archivos cuyo contenido no es el que se generaría hoy.

    Args:
        salidas: el contenido esperado de cada archivo.

    Returns:
        Un problema por archivo desfasado, con el comando que lo regenera.
    """
    return [
        f"{ruta.relative_to(RAIZ).as_posix()} desfasado de lo versionado: correr {COMANDO}"
        for ruta, esperado in salidas.items()
        if not ruta.is_file() or ruta.read_text(encoding="utf-8") != esperado
    ]


def revisar(armar: Callable[[Entorno], dict[Path, str]] = armar_salidas) -> list[str]:
    """Revisa la vitrina sin escribir nada: lo desfasado y las cifras sueltas del README.

    Args:
        armar: arma el contenido esperado desde el entorno.

    Returns:
        Los problemas; vacío si la vitrina está al día.
    """
    entorno = preparar_entorno()
    try:
        problemas = comparar(armar(entorno))
    except (VitrinaInvalidaError, GrabacionVencidaError, DivergenciaError) as error:
        problemas = [str(error)]
    finally:
        entorno.datos.conexion.close()
    if RUTA_README.is_file():
        problemas += buscar_cifras_sueltas(RUTA_README.read_text(encoding="utf-8"), "README.md")
    return problemas


def escribir(salidas: Mapping[Path, str]) -> int:
    """Escribe los archivos que cambiaron, con saltos de línea LF.

    Args:
        salidas: el contenido de cada archivo.

    Returns:
        Los archivos escritos.
    """
    escritos = 0
    for ruta, contenido in salidas.items():
        if ruta.is_file() and ruta.read_text(encoding="utf-8") == contenido:
            continue
        ruta.write_text(contenido, encoding="utf-8", newline="\n")
        escritos += 1
        logger.info("Escrito %s", ruta.relative_to(RAIZ).as_posix())
    return escritos


def main(argumentos: list[str] | None = None) -> int:
    """Genera la vitrina o la revisa.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si quedó al día; 1 si con ``--revisar`` algo está desfasado o falta.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Genera o revisa la vitrina del repo.")
    parser.add_argument("--revisar", action="store_true", help="solo compara, no escribe")
    opciones = parser.parse_args(argumentos)
    if opciones.revisar:
        problemas = revisar()
        for problema in problemas:
            logger.error("%s", problema)
        return 1 if problemas else 0
    entorno = preparar_entorno()
    try:
        escritos = escribir(armar_salidas(entorno))
    except (VitrinaInvalidaError, GrabacionVencidaError, DivergenciaError) as error:
        logger.error("No se pudo generar la vitrina: %s", error)
        return 1
    finally:
        entorno.datos.conexion.close()
    logger.info("Vitrina al día: %d archivos escritos", escritos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
