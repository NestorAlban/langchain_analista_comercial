from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent

DB = ROOT / 'datos' / 'ventas.db'
CONTEXTO = ROOT / 'contexto' / 'diccionario_datos.md'
LOGS = ROOT / 'logs'

MODELO_CADENA = 'gemma3:12b'
MODELO_AGENTE = 'qwen3.5:9b'

# Configuración de logging.
DEBUG = True
GUARDAR_LOGS = True

LOG_PROMPTS = False
LOG_METADATOS = False

LOG_FORMAT = (
	'%(asctime)s | %(levelname)-7s | '
	'%(module)s:%(lineno)d | %(message)s'
)

LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# No enviar datos comerciales a servicios de trazabilidad.
for key in ('LANGSMITH_TRACING', 'LANGCHAIN_TRACING_V2'):
	os.environ[key] = 'false'
