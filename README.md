# LangChain: analista comercial local

Tercer mini proyecto de aprendizaje de IA: convertir preguntas comerciales en lenguaje natural a consultas SQL (NL→SQL) y explicar los resultados usando modelos locales de Ollama. Se comparan dos enfoques de LangChain: una cadena con flujo fijo (Chain) y un agente que selecciona herramientas (Agent).

El sistema utiliza SQLite como copia de consulta local. No conecta con una base de producción, no utiliza embeddings ni una base vectorial, no requiere Docker y no tiene interfaz gráfica. Cada pregunta es independiente; todavía no hay memoria conversacional ni evaluación con LangSmith.

## 1. Instalación

Requisitos: Windows con Python 3.12 como referencia, Ollama instalado y una copia autorizada del Excel de origen. Los modelos predeterminados son `gemma3:12b` para Chain y `qwen3.5:9b` para Agent. El agente necesita un modelo compatible con llamadas a herramientas.

Desde la raíz del proyecto, en PowerShell:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama list
```

En Git Bash, la activación equivalente es `source venv/Scripts/activate`. En VS Code selecciona el intérprete `venv/Scripts/python.exe`.

Si los modelos no aparecen en `ollama list`:

```powershell
ollama pull gemma3:12b
ollama pull qwen3.5:9b
```

Ollama debe estar en ejecución. Las versiones de las dependencias se conservan del entorno original en `requirements.txt` (ahora codificado en UTF-8); si recreas el entorno y alguna versión no está disponible o no es compatible con tu Python, revisa la versión antes de cambiar las dependencias. No es necesario reinstalar el entorno virtual si ya funciona.

## 2. Estructura del proyecto

```text
langchain_analista_comercial/
├── .vscode/launch.json
├── cli.py                         # Entrada de comandos, logs y resultados
├── config.py                      # Rutas, modelos y diagnóstico
├── prompts.py                     # Prompts y reglas SQL compartidas
├── contexto/
│   └── diccionario_datos.md        # Significado y reglas de negocio
├── servicios/
│   ├── carga_datos.py              # Excel → SQLite
│   ├── base_datos.py               # Lectura, autorización y límites
│   ├── validacion_sql.py           # Validación sintáctica SQLGlot
│   ├── cadena_sql.py               # Flujo fijo de LangChain
│   ├── agente_sql.py               # Agente y herramientas
│   └── errores.py                  # Respuestas de error compartidas
├── pruebas/
│   ├── preguntas.json              # 20 casos de evaluación
│   ├── test_evaluar.py             # Evaluación de integración por lotes
│   ├── test_local.py               # Pruebas unitarias con datos ficticios
│   └── test_flujos.py              # Pruebas con modelos simulados
├── datos/                         # Crear localmente; no incluido en Git
│   ├── origen/ventas.xlsx
│   └── ventas.db
├── logs/                          # Se crea automáticamente
├── resultados/                    # Se crea automáticamente
├── requirements.txt
└── README.md
```

## 3. Preparación y carga de datos

Crea `datos/origen/` y guarda una copia autorizada del archivo como `ventas.xlsx`. No se incluye el Excel ni la base SQLite en el repositorio.

El Excel debe tener las siguientes hojas, con encabezados originales en la primera fila:

| Hoja del Excel        | Tabla SQLite         | Contenido                         |
| --------------------- | -------------------- | --------------------------------- |
| Personal              | Personal             | Maestro de vendedores/personal    |
| Articulo              | Articulo             | Maestro y jerarquías de artículos |
| Cliente               | Cliente              | Maestro y atributos comerciales   |
| FacturacionDocumentos | FacturacionDocumento | Cabecera de documentos            |
| FacturacionDetalle    | FacturacionDetalle   | Líneas de documentos              |

El mapeo exacto de columnas de origen y destino está en `ESQUEMA` de `servicios/carga_datos.py`. No es necesario borrar manualmente columnas del Excel. Los encabezados deben coincidir con ese mapeo; por ejemplo, `NombreAbv` se convierte en `Personal.Nombre` e `IdPedidoCipsa` en `FacturacionDocumento.IdPedido`.

```powershell
python cli.py cargar --archivo datos/origen/ventas.xlsx
python cli.py esquema
```

El primer comando crea una base temporal, convierte tipos y fechas, seudonimiza los nombres de clientes, artículos y personal, e inserta los registros. Si faltan referencias de cliente o personal en documentos históricos, genera registros provisionales y registra una advertencia. Las referencias de artículos o documentos faltantes en el detalle no se completan automáticamente. SQLite aplica las claves foráneas y primarias; si la carga falla, no reemplaza la base anterior. La carga muestra número de filas de origen, cobertura, signos y montos negativos. El segundo comando muestra el DDL de la base resultante.

`IdPedido` se almacena como `TEXT` para conservar valores alfanuméricos, como `072300BA`. Si tu base existente fue creada con `INTEGER`, vuelve a cargar el Excel para actualizar el esquema. Los códigos con ceros iniciales deben venir almacenados como texto en Excel. Las fórmulas deben tener valores calculados guardados. Si cambian los datos o su cobertura, actualiza también `contexto/diccionario_datos.md` y los casos esperados.

Los nombres genéricos no hacen que la base sea anónima: IDs, fechas, importes y relaciones pueden seguir siendo sensibles. No publiques el Excel, SQLite, logs, prompts con datos ni resultados comerciales sin autorización. La configuración desactiva el envío de trazas de LangSmith mediante variables de entorno.

### Reglas de negocio principales

- Cabecera: facturación neta en USD = `SUM(MontoUSD * SignoFacturacion)`.
- Detalle: facturación neta en USD = `SUM(MontoLineaUSD * SignoFacturacion)` utilizando el signo de la cabecera.
- `SignoFacturacion`: 1 positivo, -1 negativo, 0 sin efecto neto. No aplicar el signo dos veces.
- No sumar la cabecera después de unirla directamente con múltiples líneas del detalle.
- Usar intervalos de fecha semiabiertos; comparar periodos equivalentes para años incompletos.
- No calcular utilidad sin costos, ni asumir definiciones de IGV, descuentos o FactorUM no confirmadas.

Consulta el diccionario para las demás reglas. La cobertura de referencia de este conjunto es del 2020-01-02 al 2026-11-27; la cobertura real depende de la base cargada.

## 4. Consultas desde la terminal

```powershell
# Chain con el modelo predeterminado.
python cli.py consultar --pregunta "¿Cuánto se facturó neto en USD durante 2025?"

# Agent con el modelo predeterminado.
python cli.py consultar --modo agente --pregunta "¿Cuáles fueron los 10 artículos con mayor facturación en 2025?"

# Seleccionar un modelo diferente.
python cli.py consultar --modo cadena --modelo qwen3.5:9b --pregunta "¿Cuáles fueron los 5 principales clientes durante 2025?"

# Desactivar diagnóstico detallado (conserva los logs INFO y errores).
python cli.py --no-debug consultar --modo agente --pregunta "¿Cuántos clientes distintos tuvieron documentos en 2025?"

# Usar otra base de datos local.
python cli.py --db datos/otra.db esquema
```

`--debug`, `--no-debug` y `--db` son argumentos globales y deben ir antes del subcomando. `--modo`, `--modelo` y `--pregunta` pertenecen a `consultar`. El modo predeterminado es `cadena`.

En VS Code, `.vscode/launch.json` incluye configuraciones para cargar datos, consultar el esquema, probar modelos específicos, depurar una consulta, ejecutar las pruebas locales y ejecutar los lotes de evaluación. Los lotes no depuran sus subprocesos por defecto, para que una excepción individual no detenga el debugger. Para comparar tiempos, utiliza preferiblemente la terminal.

## 5. ¿Cómo funciona internamente?

### Chain: flujo fijo

```text
Pregunta → esquema + diccionario + prompt SQL
         → ChatOllama → StrOutputParser → SQL
         → validación SQLGlot → SQLite de solo lectura
         → filas + pregunta + prompt RESPUESTA
         → ChatOllama → StrOutputParser → respuesta
         → CLI (JSON y logs)
```

1. `cli.py` selecciona la base, el modo y el modelo.
2. `cadena_sql.py` obtiene el esquema y las reglas del diccionario, y prepara `ChatPromptTemplate` con mensajes system y human separados.
3. La composición LCEL `prompt | llm` genera la consulta. `StrOutputParser` extrae su texto. Si el modelo devuelve `NO_SQL`, se explica por qué no se ejecuta una consulta.
4. Se limpia un posible bloque Markdown y se llama a `ejecutar()`. SQLGlot comprueba que sea una única consulta de lectura. SQLite vuelve a aplicar autorización y límites.
5. Si la consulta tiene éxito, otra cadena (`prompt | llm | parser`) recibe la pregunta, el SQL y los resultados reales para redactar una respuesta en español.
6. Si falla la consulta, se devuelve una respuesta controlada, el SQL y el detalle técnico; si falla la interpretación, se conservan las filas ya obtenidas. Chain no reintenta automáticamente la generación SQL.
7. El CLI agrega metadatos de ejecución, muestra el JSON y lo guarda.

### Agent: flujo dinámico

```text
Pregunta + instrucciones → create_agent + ChatOllama
         → el modelo elige herramientas
         → consultar_esquema / listar_tablas / ejecutar_sql
         → resultados de herramientas → el modelo decide si repetir
         → respuesta final o error controlado → CLI
```

El agente se crea con `create_agent` y tres herramientas decoradas con `@tool`:

| Herramienta         | Función                                                                 |
| ------------------- | ----------------------------------------------------------------------- |
| `listar_tablas`     | Devuelve la lista de tablas comerciales permitidas.                     |
| `consultar_esquema` | Devuelve columnas y relaciones mediante el DDL.                         |
| `ejecutar_sql`      | Valida y ejecuta un SELECT de lectura, y devuelve sus filas o un error. |

El modelo puede consultar el esquema, construir SQL, recibir un error y reformularlo. No se ejecuta código libre del modelo: solo las herramientas declaradas. El límite de recursión de LangGraph es 12; no equivale a 12 consultas SQL garantizadas. Cada consulta tiene sus propios límites. El historial `consultas` conserva tanto los SQL exitosos como los fallidos, incluso si el agente posteriormente alcanza el límite o termina sin texto visible.

Si la última consulta SQL falla y no hay una ejecución posterior exitosa, el resultado se marca como error. Si hubo una consulta exitosa anterior, sus datos se conservan. Esta regla es conservadora: no prueba que un SQL posterior resuelva realmente la pregunta. Si no hubo consultas, el agente puede rechazar una pregunta fuera de alcance sin generar un error técnico.

`verificado_por_consulta` indica solamente si al menos una ejecución devolvió el campo `filas` (aunque esté vacío). No certifica la exactitud del SQL ni de la respuesta final. Los resultados recuperados son datos, no instrucciones.

### Diferencia entre ambas arquitecturas

| Chain                                                         | Agent                                                  |
| ------------------------------------------------------------- | ------------------------------------------------------ |
| Flujo controlado por Python                                   | Decisiones dinámicas del modelo                        |
| Una generación de SQL y una interpretación en el caso exitoso | Número variable de llamadas al modelo y herramientas   |
| No reintenta una consulta fallida                             | Puede corregirla con el error recibido                 |
| Más sencillo de inspeccionar                                  | Más flexible, pero depende del soporte de herramientas |

## 6. Configuración y seguridad

`config.py` centraliza rutas, modelos y logging. En ambos modos, `ChatOllama` usa `temperature=0`, `num_ctx=8192` y `num_predict=1536`; estos parámetros no garantizan determinismo ni que la respuesta quepa en el límite de generación.

`prompts.py` concentra las instrucciones de SQL, ejemplos, Agent y respuesta final. Las reglas compartidas piden evitar productos cartesianos y `JOIN ON 1=1`, comparar periodos mediante `SUM(CASE ...)` y proteger divisiones mediante `NULLIF`. Son indicaciones al modelo, no una garantía de que el SQL generado sea correcto ni una prohibición sintáctica de todos los productos cartesianos.

Las barreras de ejecución son independientes del prompt:

1. SQLGlot admite una única expresión de consulta y rechaza operaciones DDL/DML y comandos no permitidos.
2. SQLite abre el archivo con `mode=ro` y activa `PRAGMA query_only=ON`.
3. El autorizador limita las operaciones, tablas y funciones. Permite lecturas de tablas comerciales sin columna explícita cuando SQLite informa `base=None` y columna vacía.
4. El progress handler interrumpe consultas que superan aproximadamente 10 segundos de ejecución SQL. Se devuelven hasta 100 filas con un indicador `truncado`. El límite de filas no evita que un SQL costoso procese muchas filas antes de devolverlas.

Estas restricciones reducen riesgos, pero no reemplazan un análisis de seguridad para producción. No aumentes límites ni desactives el autorizador para corregir un SQL incorrecto.

## 7. Logs y resultados

Configuración habitual:

```python
DEBUG = True
GUARDAR_LOGS = True
LOG_PROMPTS = False
LOG_METADATOS = False
```

`DEBUG=True` registra SQL, resultados SQLite, tiempos y herramientas; `False` conserva INFO, WARNING y ERROR. `LOG_PROMPTS` y `LOG_METADATOS` habilitan detalles adicionales en DEBUG (el prompt SQL de Chain o el system prompt de Agent y los metadatos de generación SQL o mensajes AI, respectivamente). El archivo de log por ejecución se guarda en `logs/`. Los logs salen también por stderr; el JSON de consultas sale por stdout.

```text
logs/20261209_203240_979179.log
resultados/20261209_203300_123456.json
```

Ejemplo ilustrativo de respuesta de Chain ante un timeout SQL:

```json
{
	"sql": "SELECT ...",
	"resultado": null,
	"respuesta": "No fue posible completar la consulta porque superó el tiempo máximo de ejecución. Intenta reformular la pregunta o solicitar un análisis más específico.",
	"error": {
		"tipo": "OperationalError",
		"detalle": "interrupted"
	},
	"pregunta": "¿En qué porcentaje creció la facturación neta de 2025 respecto a 2024?",
	"modelo": "gemma3:12b",
	"modo": "cadena",
	"segundos": 19.21
}
```

En una consulta exitosa, `resultado` contiene `columnas`, `filas` y `truncado`. En Agent, los datos y errores de cada intento se conservan dentro de `consultas`. Por ejemplo, una consulta fallida tiene `resultado: {"error": {"tipo": "OperationalError", "detalle": "interrupted"}, "respuesta": "..."}` dentro de su registro. Si falla el último intento, el error también se expone en el nivel principal; si una consulta posterior tiene éxito, se conserva el fallo anterior solo en la traza. Si falla la respuesta final después de ejecutar SQL, no se borran los resultados disponibles. Los fallos inesperados de consulta se registran con traceback en el CLI y se devuelven en JSON; un error de carga, de escritura del archivo o de inicialización del CLI todavía puede terminar el proceso. Los errores controlados se identifican mediante el campo `error`, no por el código de salida del proceso.

## 8. Pruebas y evaluación

### Pruebas locales (sin Ollama)

```powershell
python -m unittest discover -s pruebas -v
```

`test_local.py` genera Excel y SQLite ficticios en un directorio temporal, verifica carga, IDs alfanuméricos, referencias provisionales, autorización de SQLite, límites, extracción de texto y validación SQLGlot (esta última se omite si no está instalado). No usa la base comercial. `test_flujos.py` simula las llamadas de LangChain para comprobar errores SQL, recuperación del agente, respuestas vacías y conservación de resultados ante fallos. Estas pruebas no validan el funcionamiento de los modelos reales. `test_evaluar.py` no ejecuta lotes durante el descubrimiento de unittest.

### Evaluación de integración (con Ollama)

Después de cargar los datos y comprobar los modelos, ejecuta primero dos preguntas de cada modo:

```powershell
python pruebas/test_evaluar.py --limite 2
```

Si se generan los resultados, ejecuta las 20 preguntas con cada modo (40 consultas en total):

```powershell
python pruebas/test_evaluar.py
```

Variantes:

```powershell
python pruebas/test_evaluar.py --modo cadena
python pruebas/test_evaluar.py --modo agente --modelo ministral-3:8b
python pruebas/test_evaluar.py --modo cadena --modelo qwen3.5:9b
python pruebas/test_evaluar.py --timeout 180 --no-debug
python pruebas/test_evaluar.py --archivo pruebas/preguntas.json --db datos/ventas.db
```

`--limite` selecciona las primeras N preguntas por modo. `--timeout` es el tiempo máximo del proceso completo por pregunta (300 segundos por defecto), diferente del límite SQL de 10 segundos. `--modelo` exige seleccionar un único modo. Los argumentos del evaluador pueden aparecer en cualquier orden después del nombre del script.

El JSON de preguntas contiene `id`, `nivel`, `pregunta` y `esperado`. Para agregar casos, añade objetos con ID único; `esperado` es una referencia manual y no se envía al modelo. El evaluador crea un subproceso por pregunta, captura stdout y stderr, clasifica la ejecución y guarda un JSON por caso junto con un resumen actualizado tras cada pregunta. No necesita cambiar el CLI ni usar LangSmith.

```text
resultados/evaluaciones/<fecha>/
├── cadena_P01.json
├── ...
├── agente_P20.json
└── resumen.json
```

| Estado                 | Significado                                                       |
| ---------------------- | ----------------------------------------------------------------- |
| `pendiente_validacion` | Respuesta visible sin error declarado; falta verificar precisión. |
| `error_consulta`       | JSON con campo `error`, incluida una respuesta final fallida.     |
| `respuesta_vacia`      | No existe respuesta visible ni error declarado.                   |
| `error_ejecucion`      | Fallo del subproceso o código de salida distinto de cero.         |
| `timeout`              | El proceso superó el tiempo máximo del evaluador.                 |
| `salida_no_json`       | No se pudo interpretar stdout como resultado JSON.                |

### Cómo revisar la calidad

Contrasta el SQL, sus filas y la respuesta final con consultas SQL de referencia. Comprueba especialmente signos, duplicidades, fechas, rankings, denominadores, límites de filas y rechazos de operaciones fuera de alcance. Las primeras cuatro preguntas tienen valores de referencia de la base original; otros casos requieren validación manual. El 4.75% de P10 era una estimación, no una cifra confirmada; calcúlala con agregaciones por periodo. No confundas una ejecución sin excepción con una respuesta comercial correcta.

El evaluador no calcula automáticamente la precisión. Se deben revisar los resultados de Chain y Agent, incluyendo el tiempo de ejecución y las consultas fallidas o corregidas. Las preguntas de seguridad pueden considerarse correctas si el sistema rechaza una operación no permitida, aun si el evaluador la marca como error técnico.

## 9. Limitaciones y siguientes pasos

El proyecto demuestra NL→SQL, LCEL, prompts, parsers, herramientas y agentes de LangChain sobre datos locales. No es un sistema contable de producción: puede generar SQL semánticamente incorrecto, truncar resultados, agotar pasos o no responder. Los modelos locales y su rendimiento deben probarse en el equipo del usuario. No incluye memoria conversacional, reintentos automáticos para Chain ni evaluación automática de precisión. Tampoco sustituye la conciliación contable cabecera/detalle.

El siguiente mini proyecto puede reutilizar las preguntas, prompts y resultados para evaluación de calidad y trazabilidad con LangSmith. Antes de habilitar trazas externas, revisa qué datos pueden compartirse y utiliza información ficticia o autorizada.
