from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'datos' / 'ventas.db'
CONTEXTO = ROOT / 'contexto' / 'diccionario_datos.md'
MODELO_CADENA = 'gemma3:12b'
MODELO_AGENTE = 'qwen3.5:9b'
# No enviar datos comerciales a servicios de trazabilidad.
for key in ('LANGSMITH_TRACING', 'LANGCHAIN_TRACING_V2'):
	os.environ[key] = 'false'
