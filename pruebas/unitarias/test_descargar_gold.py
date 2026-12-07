"""Pruebas de la descarga del producto gold con un release simulado, sin red.

Entradas  : un producto de dos tablas armado aquí con DuckDB, servido por ``httpx2.MockTransport``.
Salidas   : la carpeta temporal de cada prueba, con los datos descargados y su ``gold.duckdb``.
"""

import hashlib
import json
from pathlib import Path

import duckdb
import httpx2
import pytest

from herramientas.descargar_gold import (
    NOMBRE_BASE,
    NOMBRE_MANIFIESTO,
    DescargaInvalidaError,
    Producto,
    sincronizar,
)

REPOSITORIO = "dueno/productor"
VERSION = "gold-v1"
TABLAS = {"dim_canal": 3, "hecho_incidente": 5}


class Release:
    """Release simulado: sirve sus archivos por URL y cuenta los pedidos."""

    def __init__(self, archivos: dict[str, bytes]) -> None:
        self.archivos = archivos
        self.pedidos: list[str] = []

    def responder(self, pedido: httpx2.Request) -> httpx2.Response:
        self.pedidos.append(pedido.url.path)
        prefijo = f"/{REPOSITORIO}/releases/download/{VERSION}/"
        nombre = pedido.url.path.removeprefix(prefijo)
        if not pedido.url.path.startswith(prefijo) or nombre not in self.archivos:
            return httpx2.Response(404)
        return httpx2.Response(200, content=self.archivos[nombre])

    def fabrica(self) -> httpx2.Client:
        return httpx2.Client(transport=httpx2.MockTransport(self.responder))


def sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


@pytest.fixture
def archivos(tmp_path) -> dict[str, bytes]:
    """Los Parquet y el manifiesto de un producto de dos tablas."""
    origen = tmp_path / "origen"
    origen.mkdir()
    contenidos = {}
    with duckdb.connect() as conexion:
        for nombre, filas in TABLAS.items():
            ruta = origen / f"{nombre}.parquet"
            # La ruta y la cantidad de filas son de la prueba, no de una entrada.
            conexion.execute(
                f"COPY (SELECT range AS Id FROM range({filas})) TO '{ruta.as_posix()}' "  # noqa: S608
                "(FORMAT parquet);"
            )
            contenidos[ruta.name] = ruta.read_bytes()
    manifiesto = {
        "version": VERSION,
        "tablas": [
            {
                "nombre": nombre,
                "archivo": f"{nombre}.parquet",
                "sha256": sha256(contenidos[f"{nombre}.parquet"]),
                "filas": filas,
            }
            for nombre, filas in TABLAS.items()
        ],
        "cifras_control": [{"codigo": "incidentes", "valor": 5}],
    }
    contenidos[NOMBRE_MANIFIESTO] = json.dumps(manifiesto).encode("utf-8")
    return contenidos


def producto(archivos: dict[str, bytes], huella: str | None = None) -> Producto:
    return Producto(REPOSITORIO, VERSION, huella or sha256(archivos[NOMBRE_MANIFIESTO]))


def contar_filas(datos: Path) -> dict[str, int]:
    with duckdb.connect(str(datos / NOMBRE_BASE), read_only=True) as conexion:
        return {
            nombre: conexion.execute(f"SELECT COUNT(*) FROM {nombre};").fetchone()[0]  # noqa: S608
            for nombre in TABLAS
        }


def test_la_primera_descarga_baja_todo_y_arma_la_base(archivos, tmp_path):
    release = Release(archivos)
    datos = tmp_path / "datos"
    assert sincronizar(producto(archivos), datos, release.fabrica) == 3
    assert contar_filas(datos) == TABLAS
    assert sorted(ruta.name for ruta in (datos / VERSION).iterdir()) == sorted(archivos)


def test_con_todo_verificado_no_descarga_ni_reescribe_nada(archivos, tmp_path):
    release = Release(archivos)
    datos = tmp_path / "datos"
    sincronizar(producto(archivos), datos, release.fabrica)
    pedidos = len(release.pedidos)
    marca_base = (datos / NOMBRE_BASE).stat().st_mtime_ns
    assert sincronizar(producto(archivos), datos, release.fabrica) == 0
    assert len(release.pedidos) == pedidos
    assert (datos / NOMBRE_BASE).stat().st_mtime_ns == marca_base


def test_un_parquet_local_alterado_se_vuelve_a_descargar(archivos, tmp_path):
    release = Release(archivos)
    datos = tmp_path / "datos"
    sincronizar(producto(archivos), datos, release.fabrica)
    (datos / VERSION / "dim_canal.parquet").write_bytes(b"alterado")
    assert sincronizar(producto(archivos), datos, release.fabrica) == 1
    assert contar_filas(datos) == TABLAS


def test_una_huella_que_no_coincide_frena_sin_escribir(archivos, tmp_path):
    release = Release(archivos)
    datos = tmp_path / "datos"
    with pytest.raises(DescargaInvalidaError, match="Huella del manifiesto inválida"):
        sincronizar(producto(archivos, huella="0" * 64), datos, release.fabrica)
    assert not datos.exists()


def test_un_release_ausente_frena_con_un_mensaje_claro(archivos, tmp_path):
    release = Release({})
    mensaje = "el release gold-v1 de dueno/productor no existe"
    with pytest.raises(DescargaInvalidaError, match=mensaje):
        sincronizar(producto(archivos), tmp_path / "datos", release.fabrica)


def test_un_parquet_publicado_alterado_frena_sin_dejarlo_en_disco(archivos, tmp_path):
    release = Release({**archivos, "hecho_incidente.parquet": b"alterado"})
    datos = tmp_path / "datos"
    with pytest.raises(DescargaInvalidaError, match="sha256 inválido en hecho_incidente.parquet"):
        sincronizar(producto(archivos), datos, release.fabrica)
    assert not (datos / VERSION / "hecho_incidente.parquet").exists()
    assert not (datos / NOMBRE_BASE).exists()
