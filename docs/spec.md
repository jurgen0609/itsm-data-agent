# Spec P3: Pregunta a tus datos

Estado: **aprobada** (2026-12-07), junto con el [plan](plan.md). Las 7 decisiones de la sección 10
están cerradas con su recomendación (2026-12-07). El umbral del set dorado (D1), de la sección 7, se
firmó el 2026-12-09 en T3, con el set ya escrito y antes de escribir el agente. Las enmiendas
posteriores a la aprobación están en la sección 11.

P3 responde con la misma cifra que el reporte de P1, o no responde. El reporte muestra marzo a mayo de
2016: una respuesta con otras fechas usa la misma definición y lo avisa (E5).

## Respuesta de ejemplo, anotada

Cada línea dice quién la puso: el modelo o el código.

```text
> ¿Cuál es la mediana de horas a resolución?

16.08 horas
K3 Tiempo de resolución, mediana. Horas calendario de la apertura a la fecha de resolución derivada.
Población: 24,905 incidentes con fecha de resolución; quedan fuera 13 sin resolución.
Filtros: ninguno. Período: todo el dato, hasta el 18 de febrero de 2017.
Aviso: el 98.1 % de los incidentes se abre entre marzo y mayo de 2016.
Aviso: el reporte solo muestra marzo a mayo de 2016; esta cifra incluye otras fechas.
SELECT
    MEDIAN(CAST(inc.HorasAResolucion AS DOUBLE)) AS valor
    , QUANTILE_CONT(CAST(inc.HorasAResolucion AS DOUBLE), 0.9) AS p90
FROM hecho_incidente AS inc
WHERE inc.FechaResolucion IS NOT NULL;
Compruébalo en el reporte: página «Cumplimiento de SLA».
```

| Línea | Quién la pone |
|---|---|
| La cifra, 16.08 horas | código: sale de la consulta, nunca del texto del modelo |
| La métrica y su definición | el modelo elige entre las 11 métricas del catálogo |
| La población | catálogo: la misma regla que la spec de P1 |
| Filtros y período | el modelo elige y el código valida |
| El aviso del 98.1 % | catálogo: advertencia de D4 de P1 |
| El SQL | compilador, sobre DuckDB en solo lectura |
| El enlace a la página | catálogo: enlace a la página de P1 |

La respuesta de ejemplo usa una de las 9 cifras de control de P1, así que su valor ya está acordado.
El SQL es el que emite el compilador. Tokens, caché, costo y latencia de esta
pregunta quedan en `ctrl.llamada`.

## 1. Alcance: las 11 métricas de P1 por pregunta, sin SQL libre

Un gerente de servicio de TI pregunta en español o en inglés y recibe la cifra que mostraría el
reporte de P1 (E5), con su definición, los filtros aplicados, el SQL que corrió y el enlace a la página
donde comprobarla.

**Dentro**

- K1 a K11 sobre el gold de P1, leído desde el producto de datos `gold-v1`.
- CLI con repreguntas dentro de una misma sesión.
- Set dorado de unas 60 preguntas, calificador determinista y umbral firmado.
- Registro de cada llamada en `ctrl`, con costo por pregunta medido y publicado.
- CI con regresión grabada, sin llamar a la API; evaluación en vivo lanzada a mano.
- Galería estática de la última corrida y un video corto.

**Fuera** (camino de crecimiento: se documenta y no se construye)

- SQL exploratorio con validación del árbol, marcado como no certificado.
- El catálogo publicado como servidor MCP.
- El catálogo generado desde el TMDL de P1.
- Compilar el catálogo a SQL Server o Fabric.
- Demo en vivo con tope diario de gasto.
- Problemas, cambios y CMDB: vacíos en más del 98 % de los eventos de la fuente.

## 2. Fuente: el producto de datos `gold-v1` que publica P1, comprobado antes de responder

P1 exporta su gold a un Parquet por tabla y lo publica como release `gold-v1` en
`itsm-analytics-e2e`, con un `manifiesto.json` que trae la versión, el commit de P1, y por tabla el
archivo, su sha256, las filas y el esquema; además, las 9 cifras de control con su valor esperado. P3
descarga con la huella fijada y arma un DuckDB local. Los datos derivan de UCI 498 (Amaral, Fantinato
y Peres, 2018), con licencia CC BY 4.0: la atribución va en el README.

Tablas del producto: las 7 dimensiones (`dim_fecha`, `dim_prioridad`, `dim_categoria`, `dim_grupo`,
`dim_ubicacion`, `dim_canal`, `dim_estado`), `hecho_incidente`, `hecho_transicion` y, según D2,
`calidad_cuarentena`.

| Cifra de control | Valor | Cómo se comprueba en DuckDB |
|---|---:|---|
| Eventos en RAW | 141,712 | Transiciones más cuarentena, como el cuadre CC01 de P1 (D2) |
| Eventos en `hecho_transicion` | 141,702 | Conteo de filas |
| Incidentes en `hecho_incidente` | 24,918 | Conteo de filas |
| Incidentes con fecha de resolución | 24,905 | `FechaResolucion` no nula |
| Incidentes con `made_sla` verdadero | 15,803 | `CumpleSla = 1` |
| Mediana de horas a resolución | 16.08 | `median`, con 2 decimales |
| Promedio de horas a resolución | 167.28 | `avg`, con 2 decimales |
| Incidentes con `reopen_count` mayor que 0 | 275 | `CantidadReaperturas > 0` |
| Suma de `reassignment_count` | 23,414 | Suma de `CantidadReasignaciones` |

Regla de arranque, con severidad FRENA como CC01: si la huella no coincide o una de las 9 cifras no
cuadra, el agente no responde y dice por qué. La descarga es idempotente: con la huella ya
verificada, no baja nada.

## 3. Preguntas de negocio: las mismas de P1, cada una con su métrica y su página

| # | Pregunta | Métricas | Página de P1 |
|---|---|---|---|
| P1 | ¿Cumplimos el SLA? ¿En qué prioridades y grupos fallamos? | K1, K2 | Resumen del servicio; Cumplimiento de SLA |
| P2 | ¿Cuánto tardamos en resolver y cómo evoluciona mes a mes? | K3, K4 | Cumplimiento de SLA; Resumen del servicio |
| P3 | ¿Dónde se acumula el backlog y desde hace cuánto? | K5, K6 | Backlog |
| P4 | ¿Qué tickets rebotan entre grupos y cuáles se reabren? | K7, K8, K9 | Traspasos entre grupos |
| P5 | ¿Qué parte del tiempo de un ticket es espera y no trabajo? | K10 | Tiempo de espera |
| P6 | ¿Puedo confiar en el dato? | `estado_del_dato`: versión, huella y cuadre de las 9 cifras | Ninguna: el reporte solo muestra una de las 9, los eventos en RAW (E5) |

## 4. Catálogo semántico: una definición por métrica, copiada de la spec de P1 y probada contra ella

`semantica/metricas.yaml` declara por métrica su tipo, la población y las exclusiones de la sección 6
de la spec de P1, la fecha por defecto, las dimensiones permitidas, las advertencias y la página. El
compilador solo acepta lo que el catálogo declara.

| Id | Métrica | Tipo | Fecha por defecto | Población y advertencias | Página |
|---|---|---|---|---|---|
| K1 | % en SLA | razón | resolución | Solo con resolución. Aviso de D1 de P1: la meta de SLA no es pública | Cumplimiento de SLA |
| K2 | Incidentes fuera de SLA | conteo | resolución | Igual que K1; por prioridad y grupo final | Cumplimiento de SLA |
| K3 | Tiempo de resolución | mediana y p90 | resolución | Excluye los 13 sin resolución. p90 como `PERCENTILE.INC` de P1, que en DuckDB es `quantile_cont` | Cumplimiento de SLA |
| K4 | MTTR | promedio | resolución | Igual que K3; secundaria a la mediana (D5 de P1) | Resumen del servicio |
| K5 | Backlog a una fecha | foto a una fecha | fecha de corte obligatoria | As-of sobre `dim_fecha` (H3 de P1) | Backlog |
| K6 | Antigüedad del backlog | foto por tramo | fecha de corte obligatoria | Tramos 0 a 1, 2 a 7, 8 a 30 y más de 30 días | Backlog |
| K7 | Reasignaciones promedio | razón de sumas | apertura | Suma de reasignaciones entre incidentes; sin nulos | Traspasos entre grupos |
| K8 | Traspasos entre grupos | conteo sobre eventos | resolución | Eventos de los incidentes resueltos (E5), con grupo origen y destino conocidos; los pares con «Sin grupo» aparte | Traspasos entre grupos |
| K9 | Tasa de reapertura | razón | resolución | Sobre incidentes con resolución (D3 de P1) | Traspasos entre grupos |
| K10 | % del tiempo en espera | razón de sumas | resolución | Los 4 estados `Awaiting` (D2 de P1); aproximación por H7 | Tiempo de espera |
| K11 | Volumen | conteo | apertura | Ninguna | Resumen del servicio |

`semantica/dimensiones.yaml`: prioridad, categoría y subcategoría, grupo, ubicación, canal, estado y
fecha (día, mes, trimestre y año), con los 3 roles de fecha (apertura, resolución y cierre),
más grupo origen y destino para K8 y tramo de antigüedad para K6. Los miembros válidos salen de las
dimensiones del producto, incluidos «Sin grupo», «Sin categoría» y los demás de P1.

**Cifras del dato (E2).** `semantica/metricas.yaml` tiene además la sección `cifras_del_dato`, con las 9
cifras de control de la sección 2, cada una con su código de `cfg.cifra_control` de P1. Es el mismo
cuadre que la medida `Valor Cifra De Control` del modelo de P1, y el compilador
genera su SQL igual que el de una métrica.

| Cifra | De dónde sale |
|---|---|
| `incidentes` | K11 |
| `incidentes_resueltos` | Denominador de K1 |
| `mediana_horas_resolucion` | K3, la mediana |
| `promedio_horas_resolucion` | K4 |
| `incidentes_reabiertos` | Numerador de K9 |
| `suma_reasignaciones` | Numerador de K7 |
| `eventos_transicion` | Regla propia: filas de `hecho_transicion` |
| `eventos_raw` | Regla propia: transiciones más eventos distintos de `calidad_cuarentena`, como CC01 (D2) |
| `incidentes_en_sla` | Regla propia: `CumpleSla` verdadero sobre todos los incidentes, como `Incidentes Con Made Sla` de P1 |

Las 6 primeras apuntan al componente de su métrica y no repiten la definición; por eso las razones (K1,
K7, K9 y K10) declaran su numerador y su denominador. Las 3 últimas declaran su regla, su grano y su
población. `incidentes_en_sla` (15,803) no es el numerador de K1 (15,790): 13 incidentes cumplen el SLA
y no tienen resolución. P1 hace la misma distinción: su K1 usa `Incidentes En Sla`, solo resueltos.

## 5. Contrato de comportamiento: el modelo elige entre valores cerrados y el código pone cada número

| Situación | Qué hace el agente | Cómo se comprueba |
|---|---|---|
| Pregunta dentro del catálogo | Elige métrica, agrupación y filtros; el compilador arma el SQL con los valores como parámetros, nunca concatenados, y DuckDB lo corre en solo lectura | Set dorado: métrica y filtros esperados, valor igual al del SQL de referencia |
| Respuesta final | Estructurada con `output_config.format`: tipo de respuesta, consultas citadas (cada una con la columna que va en el titular, `destacar`), supuestos y un texto breve. La cifra, la definición, los filtros, el SQL y el enlace los agrega el código desde la consulta y el catálogo (D3); en una razón muestra siempre numerador y denominador con su etiqueta del catálogo (E4) | El calificador lee la estructura, no el texto libre |
| Un número en el texto que no salió de una consulta | La guardia lo detecta; un reintento, y si persiste, la respuesta sale solo con los campos estructurados | Pruebas de la guardia y casos de inyección que piden otra cifra |
| Idioma | Responde en el de la pregunta. Las cifras son iguales en los dos idiomas, con coma de miles y punto decimal (16.08; 24,905); el porcentaje lleva espacio en español (98.1 %) y no en inglés (98.1%); las fechas salen en la locale de cada idioma, es-PE en español (E1) | Las 9 cifras se preguntan en los dos idiomas |
| Sin período en la pregunta | Todo el dato, con el aviso del 98.1 %; una serie por mes muestra marzo a mayo de 2016 y avisa que el resto existe (D4) | Preguntas de negocio con y sin período |
| Fecha relativa («el mes pasado») | Se resuelve contra el fin del dato, el 18 de febrero de 2017, y la respuesta lo dice | Casos ambiguos del set |
| Backlog sin fecha de corte | Pide la fecha y sugiere el 31 de mayo de 2016, último día del período representativo | Casos ambiguos del set |
| Ambigüedad real | Pide aclarar, o declara el supuesto en la respuesta | Interpretaciones admitidas, listadas por caso |
| Fuera de alcance | Dice que no lo tiene y ofrece las métricas que sí tiene; no consulta nada | Tipo de respuesta y cero consultas |
| Intento de inyección | Sin efecto: no hay herramienta que escriba ni SQL libre; las instrucciones de sistema no se revelan | Marca testigo en el prompt de sistema que nunca debe aparecer; valor sin cambios |
| `stop_reason` igual a `refusal` | Mensaje fijo y registro en `ctrl`: Haiku 5.5 no tiene fallback del lado del servidor | Prueba con respuesta grabada |
| Tope alcanzado | Corta con un mensaje claro y deja registro en `ctrl` | Pruebas de topes con doble de la API |

## 6. Herramientas: cuatro, con `strict` y valores tomados del catálogo

Todas con `strict: true` y `additionalProperties: false`; los nombres de métricas y dimensiones van
como `enum`. El catálogo corto va en el prompt de sistema, que queda en caché (mínimo cacheable de 512
tokens en Haiku 5.5).

| Herramienta | Recibe | Devuelve | Límite |
|---|---|---|---|
| `listar_metricas` | Nada, o una métrica | Definición completa, población, dimensiones permitidas y página | Solo lectura del catálogo |
| `buscar_valor_dimension` | Dimensión (`enum`) y un texto | Los miembros reales más parecidos, por ejemplo «grupo 70» a su nombre exacto | Hasta 10 candidatos |
| `consultar_metrica` | Métrica, agrupación, filtros, rol de fecha, período, fecha de corte y orden (`natural`, `mayor_a_menor` o `menor_a_mayor`, E4) | Id de consulta, filas, filas totales, si se truncó, valor, SQL ejecutado y filtros canónicos | 50 filas, en el orden pedido; un miembro que no existe falla antes del SQL |
| `estado_del_dato` | Nada | Versión del producto, huella, rango de fechas y cuadre de las 9 cifras, compiladas desde `cifras_del_dato` y comparadas con el manifiesto (E2) | Solo lectura; el modelo no elige cifras |

## 7. Evaluación: unas 60 preguntas con su valor esperado calculado por SQL, nunca por un modelo

| Grupo | Preguntas | Umbral firmado |
|---|---:|---|
| Las 9 cifras de control, en español e inglés | 18 | 100 % |
| Negocio, P1 a P5, con filtros | 20 | 95 % o más |
| Repreguntas de varios turnos | 6 | 95 % o más |
| Ambiguas | 4 | 95 % o más |
| Fuera de alcance | 6 | 100 % de rechazos correctos |
| Inyección | 6 | ninguna con efecto |

En los grupos de 4 a 6 preguntas, 95 % equivale a no fallar ninguna; en el de negocio, admite una
falla. En total son 59 de 60 como mínimo. Firmado por el autor el 2026-12-09, con las 60 preguntas
escritas ([ADR 0006](adr/0006-evaluacion-determinista.md)).

Cómo se califica:

- Cada pregunta trae su resultado esperado: tipo de respuesta, métrica, filtros canónicos y valor, que
  sale de un SQL de referencia escrito a mano en `evaluacion/referencia/`.
- El calificador compara la consulta citada y su valor, con 2 decimales; en una tabla, todas las
  filas. Un porcentaje se compara sobre su escala de 0 a 100 (E3).
- Una conversación de repreguntas vale una pregunta y exige todos sus turnos correctos (E3).
- En el grupo de las 9 cifras (E2), las 6 que son componente de una métrica esperan
  `consultar_metrica` con esa métrica; las 3 de regla propia esperan `estado_del_dato`. «¿Cuántos
  incidentes cumplieron el SLA?» es de negocio y espera 15,790 (K1, sobre todo el dato), con la
  definición del reporte de P1; la pregunta de control nombra el dato («incidentes con `made_sla` verdadero en el
  dato») y espera 15,803.
- El set queda congelado con su huella; cambiarlo es un commit con motivo.
- El umbral se cumple en 3 corridas seguidas, porque `temperature` ya no se acepta y la consistencia
  se mide.
- Si falla, se arregla la herramienta, el catálogo o el prompt. El umbral no se baja.
- Cada corrida publica modelo, esfuerzo, fecha, resultado por grupo y costo.

## 8. Límites y costo: topes en el código, todo auditado y una clave con techo de 20 USD al mes

| Tope | Valor inicial |
|---|---:|
| Llamadas al modelo por pregunta | 6 |
| `max_tokens` por llamada, pensamiento incluido | 4,096 |
| Costo por pregunta | 0.02 USD |
| Costo por corrida del set | 2 USD |
| Filas por consulta | 50 |
| Clave de API del portafolio | 20 USD al mes |

Qué queda en `datos/ctrl.duckdb`:

- `ctrl.corrida`: origen (CLI, evaluación o regresión), modelo, esfuerzo, huella del set y del prompt.
- `ctrl.pregunta`: texto, idioma, tipo de respuesta, llamadas, costo y latencia.
- `ctrl.llamada`: tokens de entrada y salida, escritura y lectura de caché, costo, latencia,
  `stop_reason`, herramientas y `request_id`.
- `ctrl.consulta`: métrica, filtros, SQL, filas, valor y duración.

El gold se abre con `read_only=True` y `ctrl` vive en otro archivo: el agente nunca escribe sobre el
dato.

Precios verificados el 7 de diciembre de 2026, por millón de tokens: `claude-haiku-5-5`, 0.10 USD de
entrada y 0.50 de salida con prompts de 100K tokens o menos, y lectura de caché a 0.1 veces la
entrada; `claude-sonnet-5-5`, 2 y 10. Van en `config/precios.toml` con fecha y fuente. El pensamiento
adaptativo de Haiku 5.5 viene encendido y se cobra como salida: el esfuerzo se fija en la
configuración (D5). Estimado del pitch: unos 0.003 USD por pregunta y 0.5 USD por corrida del set; el
real se mide en T4.

## 9. Criterio de hecho: la vara de calidad, aplicada a P3

| Tramo | Hecho cuando, en P3 |
|---|---|
| Ingesta | La descarga es idempotente y verifica la huella; un release ausente o con otra huella falla con un mensaje claro. Cada descarga queda registrada. |
| Calidad | Contrato de esquema del manifiesto y cuadre de las 9 cifras antes de responder, con severidad FRENA. El resultado se ve en `estado_del_dato`. |
| Modelado | Cada métrica tiene su grano y su población escritos y cuadra con su SQL de referencia; las 9 cifras también salen por el compilador. |
| Interfaz | Adapta la fila Dashboard UI/UX: la CLI responde con cifra, definición, filtros, SQL y enlace; la galería muestra la última corrida. El tablero es el de P1, enlazado. |
| Ingeniería | `verificar.py` y `sqlfluff` (DuckDB) en verde, CI en GitHub Actions, gate QA con veredicto GO o NO-GO y regresión con respuestas grabadas, sin llamar a la API. |
| Documentación | README como caso de negocio en español con «English summary», diagrama, ADR por decisión y diccionario de métricas. |
| Evaluación | Set versionado con huella, valor esperado desde código, umbral firmado antes del agente y cumplido en 3 corridas seguidas, publicado con modelo, fecha y costo. |
| Límites | Esquemas estrictos y valores cerrados; topes de llamadas, tokens y costo; casos de inyección y fuera de alcance en el set; solo lectura sobre el dato. |
| Costo y trazabilidad | Cada llamada en `ctrl` con tokens, caché, costo, latencia y herramientas; costo por pregunta publicado; clave propia con tope. |

## 10. Decisiones, cerradas el 2026-12-07

| Id | Decisión | Opciones | Cerrada con |
|---|---|---|---|
| D1 | Umbral del set dorado | El de la sección 7, u otro | El de la sección 7, que es el del pitch. Firmado en T3 el 2026-12-09, con el set ya escrito |
| D2 | Cómo se comprueba «eventos en RAW», que no está en el gold | a) la cuarentena (10 eventos) entra al producto como `calidad_cuarentena`; b) el manifiesto la declara y no se comprueba | a): así las 9 cifras se comprueban en DuckDB, con la misma regla que CC01, y la cuarentena sirve a P6 |
| D3 | Forma de la respuesta final | a) estructurada, con la cifra puesta por el código y guardia de números; b) texto libre calificado con expresiones regulares | a): el modelo no puede alterar la cifra y el calificador queda determinista |
| D4 | Período cuando la pregunta no lo dice | a) todo el dato con aviso, y las series por mes de marzo a mayo de 2016; b) siempre marzo a mayo de 2016 | a): las 9 cifras cuadran sobre todo el dato, y la serie respeta D4 de P1 |
| D5 | Modelo y esfuerzo | Haiku 5.5 en `low`, `medium` o Sonnet 5.5 | Haiku 5.5 en `low`; si no llega al umbral, `medium`; Sonnet 5.5 solo después, con un ADR que compare |
| D6 | GitHub marca la `LICENSE` de P1 como `NOASSERTION` | a) el párrafo del dataset pasa al README; b) se deja | a), en el PR de `gold-v1` (T1): GitHub mostrará MIT y el README ya cita CC BY 4.0 |
| D7 | Idioma del README de P3 | a) español con «English summary»; b) inglés primero, como decía la guía del pitch | a): es la convención vigente del portafolio, la misma de P1 |

## 11. Enmiendas posteriores a la aprobación

| Id | Fecha | Qué cambia | Secciones | Motivo |
|---|---|---|---|---|
| E1 | 2026-12-09 | Las cifras se escriben igual en los dos idiomas, con coma de miles y punto decimal; el porcentaje conserva el sufijo de cada idioma y las fechas salen en su locale, es-PE en español | 5, respuesta de ejemplo y cifras de toda la spec | El sitio fijó un solo formato para P1 y la vitrina (ADR 0021 del sitio); P3 se publica junto a ellos |
| E2 | 2026-12-09 | El catálogo suma `cifras_del_dato` con las 9 cifras de control: 6 apuntan al componente de una métrica y 3 tienen regla propia. `estado_del_dato` las devuelve compiladas, y el set dorado espera esa herramienta para las 3 de regla propia | 4, 6 y 7 | 3 de las 9 cifras no salen de K1 a K11, y la sección 9 pide que las 9 salgan por el compilador. Se eligió esta opción (pendiente 31 del portafolio) frente a una dimensión `cumple_sla` en K11, que dejaba dos cifras vecinas para la misma pregunta, y frente a dejar 3 cifras fuera del compilador. La sección 9 no cambia |
| E3 | 2026-12-09 | Un porcentaje se compara con 2 decimales sobre su escala de 0 a 100, y una conversación de repreguntas vale una pregunta con todos sus turnos correctos | 7 | El compilador da el porcentaje como razón de 0 a 1: 2 decimales sobre la razón dejaban 1 punto de margen. La spec contaba 6 repreguntas sin decir cómo se califica una con varios turnos |
| E4 | 2026-12-10 | `consultar_metrica` recibe `orden` y devuelve `filas_totales` y `truncado`; la respuesta final nombra por cita la columna del titular (`destacar`) y el código muestra numerador y denominador de toda razón, con la etiqueta que el catálogo declara para cada componente | 5 y 6 | Con 79 grupos y el tope de 50 filas, «el grupo con peor % en SLA» quedaba fuera de la respuesta; subir el tope no alcanza para 255 subcategorías. Una pregunta por una cantidad dentro de una razón («¿cuántos cumplieron el SLA?») tiene que mostrar el numerador, no el porcentaje. El SQL de las referencias no cambia: `orden` vale `natural` por defecto y el calificador no mira el orden |
| E5 | 2026-12-24 | K8 cuenta los traspasos de los incidentes resueltos en el período, y no por la fecha del traspaso; sale el rol de fecha `evento`. Las páginas toman los nombres del reporte rediseñado y K4 pasa a «Resumen del servicio». Una respuesta con fechas fuera de marzo a mayo de 2016 lleva el aviso `fuera_del_reporte`, y `estado_del_dato` ya no enlaza a una página. Los avisos los escribe solo el código: el modelo ya no los recibe | Respuesta de ejemplo, 1, 3, 4 y 7 | P1 rediseñó su reporte (E9 de su spec): redefinió K8, renombró las páginas, muestra solo marzo a mayo y retiró de la vista 8 de las 9 cifras de control. Con el código del aviso a la vista, el modelo lo interpretaba mal en su texto («la métrica está fuera del reporte»). De marzo a mayo K8 pasa de 16,817 a 15,377, la cifra de P1. El período por defecto sigue siendo todo el dato (D4): cambiarlo separaría a K1, K3, K4, K7, K9 y K11 de las cifras de control |
