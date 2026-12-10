"""LCEL: prompt | modelo | parser; validación y ejecución explícitas."""
import json
import logging
from config import CONTEXTO, LOG_PROMPTS, LOG_METADATOS
from servicios.base_datos import esquema, ejecutar
from prompts import SQL, RESPUESTA

logger = logging.getLogger(__name__)

def consultar(db, modelo, pregunta):
	from langchain_ollama import ChatOllama
	from langchain_core.prompts import ChatPromptTemplate
	from langchain_core.output_parsers import StrOutputParser

	llm = ChatOllama(
		model=modelo,
		temperature=0,
		num_ctx=8192,
		num_predict=1536
	)

	reglas = CONTEXTO.read_text(encoding='utf-8')

	# Prompt y parámetros

	prompt = ChatPromptTemplate.from_messages([
		("system", SQL),
		("human", "{pregunta}")
	])
	parametros = {
		'esquema': esquema(db),
		'reglas': reglas,
		'pregunta': pregunta
	}

	# Inspección opcional del prompt y respuesta original.
	if LOG_PROMPTS:
		logger.debug(
			"Prompt SQL:\n%s",
			prompt.invoke(parametros).to_string()
		)

	cadena = prompt | llm
	respuesta_modelo = cadena.invoke(parametros)
	metadatos = respuesta_modelo.response_metadata
	if LOG_METADATOS:
		logger.debug("Metadatos SQL: %s", metadatos)

	duracion = metadatos.get("total_duration")
	if duracion is not None:
		logger.debug(
			"Generación SQL: %.2f segundos",
			duracion / 1_000_000_000
		)

	# Extraer texto
	parser = StrOutputParser()
	sql = parser.invoke(respuesta_modelo).strip()

	# Sin sql
	if sql.startswith('NO_SQL:'):
		return {
			'respuesta': sql[7:].strip(),
			'sql': None
		}

	# Limpiar MD
	if sql.startswith('```') and sql.endswith('```'):
		sql = '\n'.join(sql.splitlines()[1:-1]).strip()

	logger.debug("SQL generado:\n%s\n", sql)

	# Validar y ejecutar consulta
	resultado = ejecutar(db, sql)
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
		ChatPromptTemplate.from_template(RESPUESTA)
		| llm
		| StrOutputParser()
	)

	respuesta = cadena_respuesta.invoke({
		'pregunta': pregunta,
		'reglas': reglas,
		'sql': sql,
		'resultado': json.dumps(
			resultado,
			ensure_ascii=False
		)
	})

	return {
		'sql': sql,
		'resultado': resultado,
		'respuesta': respuesta
	}
