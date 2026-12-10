"""LCEL: prompt | modelo | parser; validación y ejecución explícitas."""

import json
import logging
import sqlite3
from config import CONTEXTO, LOG_PROMPTS, LOG_METADATOS
from servicios.base_datos import esquema, ejecutar
from prompts import SQL, RESPUESTA
from servicios.errores import error_sql, error_respuesta, respuesta_vacia, texto_visible

logger = logging.getLogger(__name__)


def consultar(db, modelo, pregunta):
	from sqlglot.errors import SqlglotError
	from langchain_ollama import ChatOllama
	from langchain_core.prompts import ChatPromptTemplate
	from langchain_core.output_parsers import StrOutputParser

	llm = ChatOllama(model=modelo, temperature=0, num_ctx=8192, num_predict=1536)

	reglas = CONTEXTO.read_text(encoding="utf-8")

	# Prompt y parámetros

	prompt = ChatPromptTemplate.from_messages(
		[("system", SQL), ("human", "{pregunta}")]
	)
	parametros = {"esquema": esquema(db), "reglas": reglas, "pregunta": pregunta}

	# Inspección opcional del prompt y respuesta original.
	if LOG_PROMPTS:
		logger.debug("Prompt SQL:\n%s", prompt.invoke(parametros).to_string())

	cadena = prompt | llm
	respuesta_modelo = cadena.invoke(parametros)
	metadatos = respuesta_modelo.response_metadata
	if LOG_METADATOS:
		logger.debug("Metadatos SQL: %s", metadatos)

	duracion = metadatos.get("total_duration")
	if duracion is not None:
		logger.debug("Generación SQL: %.2f segundos", duracion / 1_000_000_000)

	# Extraer texto
	parser = StrOutputParser()
	sql = parser.invoke(respuesta_modelo).strip()

	# Sin sql
	if sql.upper() == 'NO_SQL' or sql.upper().startswith('NO_SQL:'):
		return {
			'respuesta': sql.partition(':')[2].strip() or 'No es posible responder esta pregunta con los datos comerciales disponibles.',
			'sql': None,
			'resultado': None
		}

	# Limpiar MD
	if sql.startswith('```') and sql.endswith('```'):
		sql = '\n'.join(sql.splitlines()[1:-1]).strip()

	logger.debug("SQL generado:\n%s\n", sql)

	# Validar y ejecutar consulta
	try:
		resultado = ejecutar(db, sql)
	except (sqlite3.DatabaseError, ValueError, SqlglotError, FileNotFoundError) as exc:
		respuesta, error = error_sql(exc)
		logger.warning("Consulta SQL fallida: %s", error['detalle'])
		return {
			'sql': sql,
			'resultado': None,
			'respuesta': respuesta,
			'error': error
		}
	logger.debug(
		"Resultado SQLite:\n"
		"Columnas: %s\n"
		"Filas (%s): %s\n"
		"Truncado: %s\n",
		", ".join(resultado["columnas"]),
		len(resultado["filas"]),
		resultado["filas"],
		resultado["truncado"]
	)

	# Generar respuesta en lenguaje natural
	cadena_respuesta = (
		ChatPromptTemplate.from_template(RESPUESTA) | llm | StrOutputParser()
	)

	try:
		respuesta = texto_visible(cadena_respuesta.invoke({
			'pregunta': pregunta,
			'reglas': reglas,
			'sql': sql,
			'resultado': json.dumps(resultado, ensure_ascii=False)
		}))
	except Exception as exc:
		logger.exception("Error generando la respuesta final")
		respuesta, error = error_respuesta(exc)
		return {'sql': sql, 'resultado': resultado, 'respuesta': respuesta, 'error': error}

	if not respuesta:
		logger.warning("La cadena terminó sin respuesta visible.")
		respuesta, error = respuesta_vacia()
		return {'sql': sql, 'resultado': resultado, 'respuesta': respuesta, 'error': error}

	return {
		'sql': sql,
		'resultado': resultado,
		'respuesta': respuesta
	}
