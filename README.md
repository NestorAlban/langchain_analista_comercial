# LangChain: analista de ventas local

Mini proyecto de aprendizaje NL→SQL. SQLite y Ollama locales; sin Docker ni embeddings.

## 1. Instalación (Git Bash)

```bash
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama list
```

## 2. Datos

Guarda una copia autorizada del Excel en `datos/origen/ventas.xlsx`. Hojas exactas: Personal, Articulo, Cliente, FacturacionDocumentos, FacturacionDetalle. Primera fila con encabezados originales. No borres columnas manualmente. El cargador conserva cinco tablas, elimina códigos internos innecesarios, documentos de identidad y redundancias; sustituye nombres por identificadores genéricos. Los IDs, importes, fechas y relaciones siguen siendo reales: esto es seudonimización, no anonimización completa. No publiques Excel, SQLite ni resultados. No se envían trazas a LangSmith.

```bash
python cli.py cargar --archivo datos/origen/ventas.xlsx
python cli.py esquema
```

La carga verifica claves primarias y foráneas, fechas, tipos y signos; no reemplaza la base anterior si falla. Si hay duplicados de IdSerieDocumento, referencias faltantes o encabezados diferentes, corrige el origen o ajusta el mapeo con evidencia; no elimines filas indiscriminadamente. Los códigos de jerarquía deben venir como texto si los ceros iniciales son significativos (Excel puede haberlos perdido). Las fórmulas deben tener valores calculados guardados. No se validan todas las reglas contables: revisa el diagnóstico de signos y montos negativos antes de consultar. Confirma IGV, descuentos, anulaciones y FactorUM en `contexto/diccionario_datos.md`.

## 3. Consultas

```bash
python cli.py consultar --pregunta "Top 10 clientes por facturación neta en 2026"
python cli.py consultar --modo agente --pregunta "Top 10 artículos por ventas en 2025"
python cli.py consultar --modelo qwen3.5:9b --pregunta "Top 10 clientes por facturación neta en 2026"
python cli.py consultar --modo agente --modelo ministral-3:8b --pregunta "Ventas por rubro en 2025"
```

Gemma 3 es el modelo de cadena por defecto; Qwen es el del agente por su soporte nativo de herramientas. Cada pregunta es independiente en esta versión. Los JSON de resultados incluyen SQL, filas, respuesta y tiempo. Si el agente no ejecuta una consulta válida, el indicador `verificado_por_consulta` es falso; verdadero no garantiza exactitud comercial.

## 4. Flujo interno

- `carga_datos.py`: lee Excel en streaming, convierte campos y crea SQLite de forma atómica.
- `base_datos.py`: obtiene esquema y ejecuta consultas con conexión de solo lectura, autorización de tablas/funciones, límite de tiempo y filas.
- `cadena_sql.py`: LCEL compone prompt, modelo y parser; Python valida y ejecuta SQL; segunda cadena interpreta resultados.
- `agente_sql.py`: `create_agent` permite al modelo llamar herramientas de esquema, listado y ejecución; puede corregir consultas; tiene límite de pasos.
- `validacion_sql.py`: SQLGlot rechaza consultas múltiples y operaciones no permitidas. SQLite aplica otra barrera.
- `config.py`: rutas y modelos; `prompts.py`: instrucciones; diccionario: semántica comercial.

## 5. Validar antes de confiar

Ejecuta `python -m unittest discover -s pruebas -v`. Las pruebas usan datos ficticios y no requieren Ollama. Después compara consultas de `pruebas/preguntas.json` con SQL manual en DB Browser. Comprueba resultados, signos, JOIN, fecha, tiempos y preguntas fuera de alcance. El límite de 100 filas puede truncar resultados. Consultas complejas pueden superar 10 segundos o la lista de funciones autorizadas. No es un sistema contable de producción. La interpretación de respuestas, el soporte de herramientas y rendimiento dependen del modelo y la instalación local.

Pendiente para una segunda iteración: evaluación batch, conversación con estado, reintentos controlados de la cadena, conciliación cabecera/detalle y comparación sistemática de modelos. No hay interfaz gráfica ni LangSmith todavía.
