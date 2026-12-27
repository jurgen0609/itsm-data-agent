"""Da el veredicto GO o NO-GO del repo, capa por capa, en local y en el CI.

Entradas  : el repo, el producto gold descargado, los informes de ``docs/qa/`` y ``gitleaks`` en el
            PATH; en local, ``GATE_VERIFICAR_RUTA`` y ``GATE_LISTA_NEGRA_RUTA`` del entorno o del
            ``.env``. No usa la clave de la API.
Salidas   : el reporte en Markdown en la salida estándar o en ``--resumen``; en local, con todas
            las capas, también ``docs/qa/gate.md``. Código 0 si es GO y 1 si es NO-GO.
Ejecución : ``.venv/Scripts/python -m herramientas.gate_qa`` corre todo; ``--capa estilo``, una
            sola. ``--nivel rapido`` es el de cada push de un pull request y ``completo``, el
            valor por defecto, el que habilita el pase a producción.
"""

import argparse
import logging
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from dotenv import dotenv_values

from agente.arranque import ProductoInvalidoError, abrir_datos
from agente.bucle import preparar
from agente.configuracion import RAIZ, RUTA_ENTORNO, leer_configuracion, leer_precio
from evaluacion.conjunto import cargar_conjunto
from evaluacion.correr import SetCambiadoError, cargar_valores
from evaluacion.informes import CORRIDAS_EXIGIDAS, elegir_vigentes, leer_informes
from herramientas.generar_vitrina import revisar as revisar_vitrina

RUTA_REPORTE_RELATIVA = "docs/qa/gate.md"
CARPETAS_SQL = ("evaluacion/referencia", "pruebas/sql_compilado", "herramientas/sql")
PRUEBA_CIFRAS = "pruebas/integracion/test_cifras_control.py"
NIVEL_RAPIDO = "rapido"
NIVEL_COMPLETO = "completo"
CAPAS_RAPIDO = ("estilo", "unitarias", "cifra_control", "semantica")
CAPAS = (*CAPAS_RAPIDO, "regresion", "seguridad", "evaluacion", "documentacion")
MODO_LOCAL = "local"
MODO_CI = "ci"
ESTADO_OK = "ok"
ESTADO_FALLA = "falla"
ETIQUETAS_ESTADO = {ESTADO_OK: "OK", ESTADO_FALLA: "FALLA"}
DOCUMENTOS_OBLIGATORIOS = (
    "README.md", "LICENSE", "docs/spec.md", "docs/arquitectura.md",
    "docs/metricas.md", "docs/galeria.md", "docs/adr/README.md", "docs/qa/README.md",
)  # fmt: skip
PATRON_ADR = re.compile(r"^docs/adr/\d{4}-[a-z0-9-]+\.md$")
SECCIONES_ADR = ("Contexto", "Decisión", "Alternativas", "Consecuencias")
RUTA_INDICE_ADR = "docs/adr/README.md"
# La plantilla enlaza un nombre de ejemplo, que no existe a propósito.
RUTA_PLANTILLA_ADR = "docs/adr/plantilla.md"
# Las grabaciones guardan el texto del modelo tal como llegó: no es redacción del repo.
CARPETA_SIN_REVISAR = "evaluacion/grabaciones/"
# Destino de un enlace o imagen de Markdown, con título opcional entre comillas.
PATRON_ENLACE = re.compile(r"\]\((?P<destino>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
PATRON_CODIGO_EN_LINEA = re.compile(r"`[^`]*`")
# Un destino con esquema (https:, mailto:) sale del repo y no se revisa.
PATRON_ESQUEMA_URL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
# Identificadores al azar de la API en las grabaciones: pueden formar un término sin serlo.
PATRON_ID_API = re.compile(r"\b(?:msg|toolu)_[0-9a-z]{20,}\b", re.IGNORECASE)
MARCA_BLOQUE_CODIGO = "```"
# Por su código: el propio archivo tampoco puede contenerlos.
CARACTERES_PROHIBIDOS = {chr(0xB7): "punto medio", chr(0x2014): "raya larga"}
EXTENSIONES_PROPIOS = {".py", ".sql"}
NOMBRES_PROPIOS = {".env.example"}
CLAVE_VERIFICAR = "GATE_VERIFICAR_RUTA"
CLAVE_LISTA_NEGRA = "GATE_LISTA_NEGRA_RUTA"
LINEAS_SALIDA = 25

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoCapa:
    """Resultado de una capa del gate.

    Attributes:
        capa: nombre de la capa, uno de ``CAPAS``.
        estado: ``ok`` o ``falla``.
        detalle: una línea que resume lo medido o la causa de la falla.
        segundos: duración de la capa.
        salida: las últimas líneas de la herramienta que falló; vacío si no falló.
    """

    capa: str
    estado: str
    detalle: str
    segundos: float = 0.0
    salida: str = ""


class CapaFallidaError(Exception):
    """Una capa no pasa: lleva la causa en una línea y la salida que la explica."""

    def __init__(self, detalle: str, salida: str = "") -> None:
        """Guarda la causa y la salida.

        Args:
            detalle: causa en una línea.
            salida: últimas líneas de la herramienta, si hay.
        """
        super().__init__(detalle)
        self.detalle = detalle
        self.salida = salida


# Utilidades de proceso, git y entorno


def ultimas_lineas(texto: str, cantidad: int = LINEAS_SALIDA) -> str:
    """Devuelve las últimas líneas no vacías de un texto.

    Args:
        texto: salida de una herramienta.
        cantidad: líneas a conservar.

    Returns:
        Las líneas, unidas por saltos de línea.
    """
    lineas = [linea for linea in texto.splitlines() if linea.strip()]
    return "\n".join(lineas[-cantidad:])


def exigir(comando: Sequence[str], descripcion: str) -> str:
    """Corre un comando desde la raíz del repo y exige que salga con 0.

    Args:
        comando: programa y argumentos.
        descripcion: nombre del paso, para el detalle de la falla.

    Returns:
        La salida estándar y la de errores, juntas.

    Raises:
        CapaFallidaError: si el comando sale con un código distinto de 0.
    """
    # Los procesos hijos de Python escriben en UTF-8 aunque la consola de Windows sea cp1252.
    entorno = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    proceso = subprocess.run(
        list(comando),
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=entorno,
        check=False,
    )
    salida = f"{proceso.stdout}\n{proceso.stderr}"
    if proceso.returncode != 0:
        raise CapaFallidaError(
            f"{descripcion}: código de salida {proceso.returncode}", ultimas_lineas(salida)
        )
    return salida


def python_modulo(*argumentos: str) -> list[str]:
    """Arma la línea de comandos que corre un módulo con el mismo intérprete del gate.

    Args:
        *argumentos: módulo y sus argumentos.

    Returns:
        El comando.
    """
    return [sys.executable, "-m", *argumentos]


def listar_versionados() -> list[str]:
    """Lista los archivos que el repo versiona o versionaría: en git y nuevos no ignorados.

    Returns:
        Las rutas relativas a la raíz, con ``/``, de los archivos que existen.
    """
    salida = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=RAIZ,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    rutas = sorted({ruta for ruta in salida.split("\0") if ruta})
    return [ruta for ruta in rutas if (RAIZ / ruta).is_file()]


def leer_ruta_entorno(clave: str) -> Path:
    """Lee del entorno o del ``.env`` la ruta de un archivo que el gate local necesita.

    Args:
        clave: variable con la ruta.

    Returns:
        La ruta.

    Raises:
        CapaFallidaError: si la variable falta o no apunta a un archivo; el mensaje no repite
            la ruta, que es de la máquina.
    """
    # Solo se toma la clave pedida: el .env también guarda la de la API, que el gate no carga.
    valor = os.environ.get(clave) or dotenv_values(RUTA_ENTORNO).get(clave)
    if not valor:
        raise CapaFallidaError(f"No se pudo leer {clave}: falta en el entorno y en .env")
    ruta = Path(valor).expanduser()
    if not ruta.is_file():
        raise CapaFallidaError(f"{clave} no apunta a un archivo")
    return ruta


def resumir_pytest(salida: str) -> str:
    """Extrae la línea final de pytest y exige que no haya pruebas saltadas.

    Args:
        salida: salida de ``pytest -q``.

    Returns:
        La línea de resumen, como ``218 passed in 89.70s``.

    Raises:
        CapaFallidaError: si alguna prueba se saltó, porque deja una parte sin verificar.
    """
    resumen = next(
        (linea.strip("= ") for linea in reversed(salida.splitlines()) if " passed" in linea),
        "sin resumen de pytest",
    )
    if "skipped" in resumen:
        raise CapaFallidaError(f"pytest saltó pruebas: {resumen}", ultimas_lineas(salida))
    return resumen


def correr_pytest(*argumentos: str) -> str:
    """Corre pytest sin dejar caché y devuelve su resumen.

    Args:
        *argumentos: rutas y opciones de pytest.

    Returns:
        La línea de resumen.
    """
    salida = exigir(python_modulo("pytest", "-q", "-p", "no:cacheprovider", *argumentos), "pytest")
    return resumir_pytest(salida)


# Revisiones puras, sin procesos


def listar_adr(archivos: Sequence[str]) -> list[str]:
    """Filtra los ADR de una lista de archivos.

    Args:
        archivos: rutas relativas, con ``/``.

    Returns:
        Las rutas de ``docs/adr/NNNN-nombre.md``.
    """
    return [ruta for ruta in archivos if PATRON_ADR.match(ruta)]


def buscar_caracteres_prohibidos(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca el punto medio y la raya larga en los archivos de texto.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz.

    Returns:
        Un problema por línea, como ``README.md:12: raya larga``.
    """
    problemas = []
    for ruta in archivos:
        if ruta.startswith(CARPETA_SIN_REVISAR):
            continue
        try:
            texto = (raiz / ruta).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Un archivo que no es UTF-8 es binario para esta revisión.
            continue
        for numero, linea in enumerate(texto.splitlines(), start=1):
            problemas.extend(
                f"{ruta}:{numero}: {nombre}"
                for caracter, nombre in CARACTERES_PROHIBIDOS.items()
                if caracter in linea
            )
    return problemas


def revisar_adr(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Revisa las secciones de cada ADR y que el índice los nombre a todos.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Los problemas encontrados.
    """
    ruta_indice = raiz / RUTA_INDICE_ADR
    indice = ruta_indice.read_text(encoding="utf-8") if ruta_indice.is_file() else ""
    problemas = []
    for ruta in listar_adr(archivos):
        texto = (raiz / ruta).read_text(encoding="utf-8")
        faltantes = [
            seccion
            for seccion in SECCIONES_ADR
            if not re.search(rf"^## {re.escape(seccion)}\s*$", texto, re.MULTILINE)
        ]
        if faltantes:
            problemas.append(f"{ruta}: faltan las secciones {', '.join(faltantes)}")
        if PurePosixPath(ruta).name not in indice:
            problemas.append(f"{RUTA_INDICE_ADR}: falta {PurePosixPath(ruta).name}")
    return problemas


def resolver_enlace(origen: str, destino: str) -> str | None:
    """Resuelve el destino relativo de un enlace a una ruta desde la raíz del repo.

    Args:
        origen: ruta del documento que tiene el enlace, relativa a la raíz.
        destino: destino del enlace, sin ancla ni consulta y ya decodificado.

    Returns:
        La ruta normalizada, o ``None`` si sale del repo.
    """
    if destino.startswith("/"):
        ruta = posixpath.normpath(destino.lstrip("/"))
    else:
        ruta = posixpath.normpath(posixpath.join(posixpath.dirname(origen), destino))
    if ruta == ".." or ruta.startswith("../"):
        return None
    return ruta


def listar_destinos(texto: str) -> list[tuple[int, str]]:
    """Lista los destinos relativos de los enlaces e imágenes de un Markdown.

    Args:
        texto: el Markdown.

    Returns:
        Cada destino con su número de línea, sin ancla ni consulta; fuera quedan los bloques y
        fragmentos de código, las URL con esquema y las anclas de la misma página.
    """
    destinos = []
    en_bloque = False
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if linea.lstrip().startswith(MARCA_BLOQUE_CODIGO):
            en_bloque = not en_bloque
            continue
        if en_bloque:
            continue
        for enlace in PATRON_ENLACE.finditer(PATRON_CODIGO_EN_LINEA.sub("", linea)):
            destino = re.split(r"[#?]", enlace["destino"], maxsplit=1)[0]
            if destino and not PATRON_ESQUEMA_URL.match(destino):
                destinos.append((numero, destino))
    return destinos


def buscar_enlaces_rotos(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca enlaces relativos de los Markdown versionados que no llegan a nada versionado.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Un problema por enlace roto, como ``README.md:12: enlace roto docs/falta.md``.
    """
    versionados = set(archivos)
    carpetas = {str(carpeta) for ruta in archivos for carpeta in PurePosixPath(ruta).parents}
    problemas = []
    for ruta in archivos:
        if not ruta.endswith(".md") or ruta == RUTA_PLANTILLA_ADR:
            continue
        texto = (raiz / ruta).read_text(encoding="utf-8")
        for numero, destino in listar_destinos(texto):
            resuelta = resolver_enlace(ruta, unquote(destino))
            if resuelta is None or (resuelta not in versionados and resuelta not in carpetas):
                problemas.append(f"{ruta}:{numero}: enlace roto {destino}")
    return problemas


def revisar_documentacion(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Revisa documentos obligatorios, ADR, enlaces y caracteres prohibidos.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Los problemas encontrados; vacío si la documentación está completa.
    """
    presentes = set(archivos)
    problemas = [f"Falta {doc}" for doc in DOCUMENTOS_OBLIGATORIOS if doc not in presentes]
    problemas.extend(revisar_adr(raiz, archivos))
    problemas.extend(buscar_enlaces_rotos(raiz, archivos))
    problemas.extend(buscar_caracteres_prohibidos(raiz, archivos))
    return problemas


def buscar_lista_negra(terminos: Sequence[str], raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca los términos de la lista negra, sin distinguir mayúsculas, en los archivos de texto.

    Args:
        terminos: términos prohibidos, uno por elemento.
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz.

    Returns:
        Un ``archivo:línea`` por coincidencia; nunca el término, que no puede salir del repo
        privado.
    """
    minusculas = [termino.casefold() for termino in terminos if termino.strip()]
    coincidencias = []
    for ruta in archivos:
        try:
            texto = (raiz / ruta).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        lineas = PATRON_ID_API.sub("", texto).casefold().splitlines()
        for numero, linea in enumerate(lineas, start=1):
            if any(termino in linea for termino in minusculas):
                coincidencias.append(f"{ruta}:{numero}")
    return coincidencias


def evaluar_informes(informes: Sequence[Mapping[str, Any]], actual: Mapping[str, str]) -> str:
    """Exige que las 3 últimas corridas completas de lo actual cumplan el umbral.

    Args:
        informes: informes de ``docs/qa/``.
        actual: modelo, esfuerzo, huella del set y del prompt vigentes.

    Returns:
        El detalle: las corridas, la fecha de la última y su costo.

    Raises:
        CapaFallidaError: si hay menos de 3 corridas de lo actual o alguna no cumple.
    """
    vigentes = elegir_vigentes(informes, actual)
    if len(vigentes) < CORRIDAS_EXIGIDAS:
        raise CapaFallidaError(
            f"Hay {len(vigentes)} corridas completas con el modelo, el set y el prompt actuales y "
            f"se necesitan {CORRIDAS_EXIGIDAS}: correr evaluacion.correr"
        )
    malas = [
        informe["corrida"][:8]
        for informe in vigentes
        if informe["cortada"] or not all(g["cumple"] for g in informe["grupos"].values())
    ]
    if malas:
        raise CapaFallidaError(f"Corridas bajo el umbral: {', '.join(malas)}")
    ultima = vigentes[-1]
    return (
        f"{CORRIDAS_EXIGIDAS} corridas en el umbral con {ultima['modelo']} en "
        f"{ultima['esfuerzo']}; la última, {ultima['fecha'][:10]}, {ultima['costo_usd']:.4f} USD"
    )


# Capas


def capa_estilo(modo: str) -> str:
    """Corre ruff y sqlfluff y, en local, el linter propio del autor.

    Args:
        modo: local suma el linter de código del autor, que vive fuera del repo.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si un linter tiene hallazgos o sqlfluff se salta un archivo.
    """
    exigir(python_modulo("ruff", "check", "."), "ruff check")
    exigir(python_modulo("ruff", "format", "--check", "."), "ruff format")
    salida = exigir(python_modulo("sqlfluff", "lint", *CARPETAS_SQL), "sqlfluff")
    # Un archivo saltado deja «All Finished!» sin haberlo revisado.
    if "skipping" in salida.casefold():
        raise CapaFallidaError("sqlfluff se saltó archivos", ultimas_lineas(salida))
    detalle = "ruff check, ruff format y sqlfluff sin hallazgos"
    if modo == MODO_CI:
        return detalle
    ruta = leer_ruta_entorno(CLAVE_VERIFICAR)
    archivos = [
        archivo
        for archivo in listar_versionados()
        if Path(archivo).suffix in EXTENSIONES_PROPIOS or Path(archivo).name in NOMBRES_PROPIOS
    ]
    exigir([sys.executable, str(ruta), *archivos], "linter de código")
    return f"{detalle}; linter de código en verde en {len(archivos)} archivos"


def capa_unitarias(_modo: str) -> str:
    """Corre las pruebas unitarias.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El resumen de pytest.
    """
    return correr_pytest("pruebas/unitarias")


def capa_cifra_control(_modo: str) -> str:
    """Comprueba la huella del producto y las 9 cifras en DuckDB.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El resumen de pytest.
    """
    return correr_pytest(PRUEBA_CIFRAS)


def capa_semantica(_modo: str) -> str:
    """Corre las demás pruebas de integración: capa semántica, agente con doble y regresión.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El resumen de pytest.
    """
    return correr_pytest("pruebas/integracion", f"--ignore={PRUEBA_CIFRAS}")


def capa_regresion(_modo: str) -> str:
    """Repite las corridas grabadas sin API.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle.
    """
    salida = exigir(python_modulo("evaluacion.regresion"), "regresión grabada")
    corridas = salida.count("Reproducida ")
    return f"{corridas} corridas grabadas reproducidas sin diferencias y en el umbral"


def capa_seguridad(modo: str) -> str:
    """Busca secretos en la historia y, en local, los términos de la lista negra.

    Args:
        modo: local suma la lista negra, que vive fuera del repo.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si falta gitleaks, encuentra algo o hay coincidencias de la lista negra.
    """
    ejecutable = shutil.which("gitleaks")
    if ejecutable is None:
        raise CapaFallidaError("Falta gitleaks en el PATH")
    exigir([ejecutable, "git", "--no-banner", "--redact", "--exit-code", "1", "."], "gitleaks")
    detalle = "gitleaks sin hallazgos en la historia"
    if modo == MODO_CI:
        return detalle
    terminos = leer_ruta_entorno(CLAVE_LISTA_NEGRA).read_text(encoding="utf-8").splitlines()
    coincidencias = buscar_lista_negra(terminos, RAIZ, listar_versionados())
    if coincidencias:
        raise CapaFallidaError(
            f"{len(coincidencias)} coincidencias de la lista negra", "\n".join(coincidencias)
        )
    return f"{detalle}; lista negra sin coincidencias"


def leer_vigente() -> dict[str, str]:
    """Calcula el modelo, el esfuerzo y las huellas de lo que hay hoy en el repo.

    Returns:
        Las claves que un informe tiene que igualar.
    """
    configuracion = leer_configuracion()
    datos = abrir_datos()
    try:
        huella_set, _ = cargar_valores(cargar_conjunto(), datos)
        preparacion = preparar(datos, configuracion, leer_precio(configuracion.modelo))
    finally:
        datos.conexion.close()
    return {
        "modelo": configuracion.modelo,
        "esfuerzo": configuracion.esfuerzo,
        "huella_set": huella_set,
        "huella_prompt": preparacion.huella,
    }


def capa_evaluacion(_modo: str) -> str:
    """Revisa que la evaluación en vivo versionada siga vigente.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle.
    """
    informes = [informe.contenido for informe in leer_informes()]
    return evaluar_informes(informes, leer_vigente())


def capa_documentacion(_modo: str) -> str:
    """Revisa documentos, ADR, enlaces, caracteres y que la vitrina siga a la última corrida.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si hay problemas, con la lista en la salida.
    """
    archivos = listar_versionados()
    problemas = revisar_documentacion(RAIZ, archivos) + revisar_vitrina()
    if problemas:
        raise CapaFallidaError(
            f"{len(problemas)} problemas de documentación", ultimas_lineas("\n".join(problemas))
        )
    return (
        f"{len(listar_adr(archivos))} ADR con sus 4 secciones y en el índice, enlaces relativos "
        f"resueltos, sin punto medio ni raya larga; README, galería y diccionario iguales a lo "
        f"que generan la última corrida, su grabación y el catálogo"
    )


FUNCIONES_CAPA: dict[str, Callable[[str], str]] = {
    "estilo": capa_estilo,
    "unitarias": capa_unitarias,
    "cifra_control": capa_cifra_control,
    "semantica": capa_semantica,
    "regresion": capa_regresion,
    "seguridad": capa_seguridad,
    "evaluacion": capa_evaluacion,
    "documentacion": capa_documentacion,
}


# Ejecución y reporte


def capas_del_nivel(nivel: str) -> tuple[str, ...]:
    """Dice qué capas exige un nivel.

    Args:
        nivel: rapido o completo.

    Returns:
        Las capas, en orden.
    """
    return CAPAS_RAPIDO if nivel == NIVEL_RAPIDO else CAPAS


def ejecutar_capa(capa: str, modo: str) -> ResultadoCapa:
    """Corre una capa y traduce su respuesta o su falla a un resultado.

    Args:
        capa: nombre de la capa.
        modo: local o ci.

    Returns:
        El resultado, con su duración.
    """
    logger.info("Capa %s: inicio", capa)
    inicio = time.monotonic()
    estado, salida = ESTADO_OK, ""
    try:
        detalle = FUNCIONES_CAPA[capa](modo)
    except CapaFallidaError as falla:
        estado, detalle, salida = ESTADO_FALLA, falla.detalle, falla.salida
    except (
        ProductoInvalidoError,
        SetCambiadoError,
        OSError,
        ValueError,
        subprocess.CalledProcessError,
    ) as error:
        estado, detalle = ESTADO_FALLA, f"No se pudo correr la capa: {error}"
    resultado = ResultadoCapa(capa, estado, detalle, round(time.monotonic() - inicio, 1), salida)
    logger.info("Capa %s: %s en %.0f s, %s", capa, estado, resultado.segundos, detalle)
    return resultado


def es_go(resultados: Sequence[ResultadoCapa]) -> bool:
    """Decide el veredicto: GO si ninguna capa falla.

    Args:
        resultados: resultado de cada capa que corrió.

    Returns:
        True si es GO.
    """
    return bool(resultados) and all(r.estado != ESTADO_FALLA for r in resultados)


def describir_version() -> str:
    """Describe el commit evaluado y si el árbol tiene cambios fuera del reporte del gate.

    Returns:
        Un texto como ``commit abc1234, árbol limpio``.
    """
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    cambios = subprocess.run(
        ["git", "status", "--porcelain", "--", ".", f":(exclude){RUTA_REPORTE_RELATIVA}"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    estado_arbol = "con cambios sin commit" if cambios else "árbol limpio"
    return f"commit {commit or 'desconocido'}, {estado_arbol}"


def armar_reporte(resultados: Sequence[ResultadoCapa], modo: str, version: str, nivel: str) -> str:
    """Arma el reporte del gate en Markdown.

    Args:
        resultados: resultado de cada capa.
        modo: local o ci.
        version: commit evaluado, de ``describir_version``.
        nivel: rapido o completo.

    Returns:
        El reporte.
    """
    veredicto = "GO" if es_go(resultados) else "NO-GO"
    momento = datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
    lineas = [
        f"# Gate QA: {veredicto}",
        "",
        f"Modo {modo}, nivel {nivel}, {version}, {momento} UTC.",
        "",
        "| Capa | Estado | Detalle | Segundos |",
        "|---|---|---|---:|",
    ]
    for resultado in resultados:
        detalle = resultado.detalle.replace("|", "\\|")
        etiqueta = ETIQUETAS_ESTADO[resultado.estado]
        lineas.append(f"| {resultado.capa} | {etiqueta} | {detalle} | {resultado.segundos:.0f} |")
    con_salida = [r for r in resultados if r.estado == ESTADO_FALLA and r.salida]
    if con_salida:
        lineas += ["", "## Salida de las capas con falla"]
    for resultado in con_salida:
        lineas += ["", f"### {resultado.capa}", "", "```text", resultado.salida, "```"]
    return "\n".join(lineas) + "\n"


def leer_argumentos(argumentos: list[str] | None) -> argparse.Namespace:
    """Interpreta la línea de comandos.

    Args:
        argumentos: argumentos a interpretar; None, los del proceso.

    Returns:
        Las opciones.
    """
    parser = argparse.ArgumentParser(description="Gate QA por capas.")
    parser.add_argument("--capa", action="append", choices=CAPAS, help="capa a correr; repetible")
    parser.add_argument("--modo", choices=(MODO_LOCAL, MODO_CI), default=MODO_LOCAL)
    parser.add_argument("--nivel", choices=(NIVEL_RAPIDO, NIVEL_COMPLETO), default=NIVEL_COMPLETO)
    parser.add_argument("--resumen", type=Path, help="archivo al que se agrega el reporte")
    return parser.parse_args(argumentos)


def publicar_reporte(reporte: str, opciones: argparse.Namespace) -> None:
    """Escribe el reporte donde corresponde.

    Args:
        reporte: reporte en Markdown.
        opciones: de ``leer_argumentos``.
    """
    es_gate_local_completo = (
        opciones.modo == MODO_LOCAL and opciones.capa is None and opciones.nivel == NIVEL_COMPLETO
    )
    if es_gate_local_completo:
        ruta = RAIZ / RUTA_REPORTE_RELATIVA
        ruta.write_text(reporte, encoding="utf-8", newline="\n")
        logger.info("Reporte en %s", RUTA_REPORTE_RELATIVA)
    if opciones.resumen is None:
        sys.stdout.write(reporte)
        return
    # newline vacío no traduce los saltos: el reporte queda en LF también en Windows.
    with opciones.resumen.open("a", encoding="utf-8", newline="") as archivo:
        archivo.write(reporte)


def main(argumentos: list[str] | None = None) -> int:
    """Corre las capas y devuelve el código del veredicto.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si es GO, 1 si es NO-GO.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    opciones = leer_argumentos(argumentos)
    capas = opciones.capa or capas_del_nivel(opciones.nivel)
    resultados = [ejecutar_capa(capa, opciones.modo) for capa in capas]
    reporte = armar_reporte(resultados, opciones.modo, describir_version(), opciones.nivel)
    publicar_reporte(reporte, opciones)
    veredicto_go = es_go(resultados)
    logger.info("Veredicto: %s", "GO" if veredicto_go else "NO-GO")
    return 0 if veredicto_go else 1


if __name__ == "__main__":
    sys.exit(main())
