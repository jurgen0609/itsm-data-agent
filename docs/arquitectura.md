# Arquitectura

Cómo responde el agente, de dónde sale cada cifra y cómo se prueba sin llamar a la API. Las decisiones están en
los [ADR](adr/README.md); el qué y el porqué, en la [spec](spec.md).

## Componentes y flujo de una pregunta

```mermaid
flowchart TB
    subgraph producto["Producto de datos de P1"]
        release["Release gold-v1<br/>Parquet y manifiesto"]
    end
    subgraph arranque["Arranque: agente/arranque.py"]
        descarga["descargar_gold.py<br/>sha256 por archivo"]
        duck["datos/gold.duckdb<br/>solo lectura"]
        cifras["9 cifras compiladas<br/>contra el manifiesto"]
    end
    subgraph turno["Un turno: agente/bucle.py"]
        cli["CLI<br/>agente/cli.py"]
        api["Messages API<br/>Haiku 5.5, esfuerzo low"]
        herramientas["4 herramientas<br/>agente/herramientas.py"]
        compilador["semantica/compilador.py<br/>catálogo YAML"]
        armado["agente/respuesta.py<br/>armado y guardia"]
        presentacion["agente/presentacion.py<br/>formato de cifras"]
    end
    ctrl["datos/ctrl.duckdb<br/>corrida, pregunta,<br/>llamada, consulta"]

    release --> descarga --> duck --> cifras
    cli -- "pregunta" --> api
    api -- "tool_use" --> herramientas
    herramientas -- "métrica, filtros,<br/>período" --> compilador
    compilador -- "SQL con parámetros" --> duck
    duck -- "filas" --> herramientas
    herramientas -- "tool_result" --> api
    api -- "respuesta estructurada" --> armado
    armado -- "corrección si hay<br/>números sueltos" --> api
    armado --> presentacion --> cli
    api -. "tokens, costo,<br/>latencia" .-> ctrl
    compilador -. "SQL y filas" .-> ctrl
```

1. **Arranque.** `descargar_gold.py` baja el manifiesto de `gold-v1`, lo compara con la huella fijada en
   `config/producto.toml`, baja cada Parquet y verifica su sha256; si todo ya está, no baja nada. `arranque.py`
   arma `gold.duckdb`, lo abre en solo lectura y compara las 9 cifras de control, compiladas desde el catálogo,
   con las del manifiesto. Una diferencia detiene el agente con el motivo.
2. **Turno.** El prompt de sistema lleva el catálogo corto y queda en caché. El modelo llama a
   `listar_metricas`, `buscar_valor_dimension`, `consultar_metrica` o `estado_del_dato` con valores cerrados
   (`enum` y esquema estricto). `consultar_metrica` compila la consulta, la corre completa y entrega hasta 50
   filas con su total.
3. **Respuesta.** El modelo devuelve una salida estructurada: idioma, tipo, consultas citadas, supuestos y texto.
   El código arma la cifra desde las filas citadas. La guardia busca en el texto números que no salen de lo
   citado y, si los hay, pide hasta 2 correcciones; si siguen, el código quita el texto o el supuesto con el
   número suelto y la respuesta queda solo con lo que sale de las consultas.
4. **Registro.** Cada llamada, consulta y turno queda en `ctrl.duckdb`, en otro archivo que el dato: tokens,
   lectura de caché, costo, latencia, herramientas, SQL y filas.

## Evaluación y regresión

```mermaid
flowchart LR
    set["evaluacion/preguntas.yaml<br/>60 preguntas, huella"] --> correr["evaluacion/correr.py<br/>con la API"]
    referencia["evaluacion/referencia/*.sql"] --> calificador["calificador<br/>determinista"]
    correr --> calificador --> informe["docs/qa/<br/>evaluacion-*.json"]
    correr --> ctrlr["ctrl.duckdb"] --> grabar["grabar_regresion.py"] --> grabaciones["evaluacion/grabaciones/"]
    grabaciones --> regresion["evaluacion/regresion.py<br/>sin API, en el CI"]
    informe --> gate["herramientas/gate_qa.py"]
    regresion --> gate
```

- El valor esperado de cada pregunta sale de un SQL de referencia escrito a mano, no del compilador ni de un
  modelo. El calificador compara la consulta citada y su valor con 2 decimales.
- La evaluación en vivo (`evaluacion.yml`) se lanza a mano. Sus informes se versionan en `docs/qa/` y la capa
  `evaluacion` del gate exige que las 3 últimas corridas completas sean del modelo, el set y el prompt actuales.
- La regresión repite las respuestas grabadas con el bucle, las herramientas, la guardia y el calificador reales.
  Si el código cambia lo que se consulta o lo que se responde, la repetición difiere y el CI frena.

## Vitrina generada

```mermaid
flowchart LR
    informes["docs/qa/evaluacion-*.json"] --> generador["herramientas/generar_vitrina.py"]
    grabaciones["evaluacion/grabaciones/"] --> generador
    catalogo["semantica/*.yaml"] --> generador
    generador --> readme["README.md<br/>bloques de cifras y ejemplo"]
    generador --> galeria["docs/galeria.md"]
    generador --> diccionario["docs/metricas.md"]
    generador -- "--revisar" --> gate["gate: capa documentacion"]
```

La vitrina no se escribe a mano. Las cifras del README salen de la última corrida completa vigente, la misma que
elige la capa `evaluacion`. La galería repite sin API la corrida grabada más reciente con la misma CLI, así que
cada bloque es lo que ve la persona. El diccionario sale del catálogo. El gate corre el generador en modo
`--revisar`: si algo difiere de lo que sale de los archivos, o si el README tiene un monto en USD o un «N de 60
preguntas» fuera de un bloque generado, da NO-GO con el comando a correr. Por qué la demo es estática:
[ADR 0008](adr/0008-demo-estatica.md).

## Camino de crecimiento

Documentado y no construido (sección 1 de la [spec](spec.md)):

| Paso | Qué cambia | Qué se conserva |
|---|---|---|
| Demo en vivo con tope diario | El bucle detrás de un endpoint con límite por visitante y la clave en un secreto del servidor | Catálogo, herramientas, guardia y `ctrl` |
| El catálogo como servidor MCP | Las 4 herramientas servidas a cualquier cliente compatible | Los esquemas estrictos y el compilador |
| El catálogo desde el TMDL de P1 | Las métricas se generan desde el modelo semántico del reporte, con una sola definición | Las pruebas contra el SQL de referencia |
| Compilar a SQL Server o Fabric | Otro dialecto en el compilador; el agente consulta el data warehouse en vez de DuckDB | El catálogo y la evaluación, que no dependen del motor |
| SQL exploratorio | Consultas fuera del catálogo, con validación del árbol y marcadas como no certificadas | Las respuestas certificadas siguen saliendo solo del catálogo |
