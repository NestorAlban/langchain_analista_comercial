"""LCEL: prompt | modelo | parser; validación y ejecución explícitas."""
import json
from config import CONTEXTO
from servicios.base_datos import esquema, ejecutar
from prompts import SQL, RESPUESTA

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

	# Info del prompt que se manda
	prompt_formateado = prompt.invoke(parametros)
	# print("\n--- PROMPT DE GENERACIÓN SQL ---")
	# for message in prompt_formateado.to_messages():
	# 	print(f"\n[{message.type}]")
	# 	print(message.content)

	# Ejecutar sin parser
	cadena = prompt | llm
	respuesta_modelo = cadena.invoke(parametros)
	# print("\n--- RESPUESTA ORIGINAL DEL MODELO ---")
	# print(respuesta_modelo.content)
	# print("\n--- METADATOS ---")
	# print(respuesta_modelo.response_metadata)

	# Extrar texto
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

	# print("\n--- SQL PROCESADO ---")
	# print(sql)

	# Validar y ejecutar consulta
	resultado = ejecutar(db, sql)
	# print("\n--- RESULTADO SQLITE ---")
	# print(resultado)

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
