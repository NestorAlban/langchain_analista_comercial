"""Agente LangChain con herramientas limitadas, historial de llamadas y tope de pasos."""

import json
import logging
import time

import config
from config import CONTEXTO
from prompts import AGENTE
from servicios.base_datos import esquema, ejecutar, TABLAS
from servicios.errores import error_sql, error_respuesta, respuesta_vacia, texto_visible

logger = logging.getLogger(__name__)


def consultar(db, modelo, pregunta):
	from langchain.agents import create_agent
	from langchain_core.tools import tool
	from langchain_ollama import ChatOllama

	traza = []
	errores_esquema = []

	# Herramientas
	@tool
	def listar_tablas() -> str:
		"""Lista tablas disponibles en la base comercial."""
		logger.debug("Herramienta: listar_tablas")
		return ", ".join(TABLAS)

	@tool
	def consultar_esquema() -> str:
		"""Obtiene columnas, claves y relaciones de las tablas."""
		logger.debug("Herramienta: consultar_esquema")
		try:
			resultado = esquema(db)
			errores_esquema.clear()
			return resultado
		except Exception as exc:
			respuesta, error = error_sql(exc)
			errores_esquema.append(error)
			logger.warning("No se pudo consultar el esquema: %s", error['detalle'])
			return json.dumps({'error': error, 'respuesta': respuesta}, ensure_ascii=False)

	@tool
	def ejecutar_sql(sql: str) -> str:
		"""Ejecuta una consulta SQLite SELECT de lectura y devuelve hasta 100 filas."""

		logger.debug("Herramienta: ejecutar_sql")
		logger.debug("SQL generado:\n%s\n", sql)

		inicio = time.monotonic()

		try:
			resultado = ejecutar(db, sql)

			logger.debug(
				"Resultado SQLite:\nColumnas: %s\nFilas (%s): %s\nTruncado: %s\n",
				", ".join(resultado["columnas"]),
				len(resultado["filas"]),
				resultado["filas"],
				resultado["truncado"],
			)

		except Exception as exc:
			respuesta, error = error_sql(exc)
			resultado = {"error": error, "respuesta": respuesta}
			logger.warning("Consulta SQL fallida: %s", exc)

		logger.debug(
			"Tiempo de ejecución SQL: %.3f segundos", time.monotonic() - inicio
		)

		traza.append({"sql": sql, "resultado": resultado})

		return json.dumps(resultado, ensure_ascii=False)

	# Modelo
	llm = ChatOllama(model=modelo, temperature=0, num_ctx=8192, num_predict=1536)

	# Prompt
	reglas = CONTEXTO.read_text(encoding="utf-8")

	system_prompt = AGENTE.format(reglas=reglas)
	if config.LOG_PROMPTS:
		logger.debug("Prompt del agente:\n%s\n", system_prompt)
	herramientas = [listar_tablas, consultar_esquema, ejecutar_sql]

	# Creación Agente
	agente = create_agent(llm, tools=herramientas, system_prompt=system_prompt)

	# Ejecución Agente
	parametros = {"messages": [{"role": "user", "content": pregunta}]}
	configuracion = {"recursion_limit": 12}

	try:
		r = agente.invoke(parametros, config=configuracion)
	except Exception as exc:
		logger.exception("Error durante la ejecución del agente")
		respuesta, error = error_respuesta(exc)
		return {
		"respuesta": respuesta,
			"consultas": traza,
			"verificado_por_consulta": any("filas" in x["resultado"] for x in traza),
			"error": error
		}

	# Depurar mensajes
	mensajes = r["messages"]

	if logger.isEnabledFor(logging.DEBUG):
		total_herramientas = 0
		total_llamadas_llm = 0

		for i, mensaje in enumerate(mensajes, start=1):
			if mensaje.type == "ai":
				total_llamadas_llm += 1

			tool_calls = getattr(mensaje, "tool_calls", [])

			total_herramientas += len(tool_calls)

			if config.LOG_METADATOS and mensaje.type == "ai":
				logger.debug(
					"Metadatos del mensaje %s: %s", i, mensaje.response_metadata
				)

		logger.debug(
			"Resumen del agente:\n"
			"Mensajes: %s\n"
			"Llamadas al LLM: %s\n"
			"Herramientas solicitadas: %s\n"
			"Consultas SQL: %s\n",
			len(mensajes),
			total_llamadas_llm,
			total_herramientas,
			len(traza),
		)

	# Respuesta Final
	ultimo_mensaje = mensajes[-1] if mensajes else None
	respuesta = texto_visible(ultimo_mensaje.content) if ultimo_mensaje and ultimo_mensaje.type == "ai" else ""
	verificado_por_consulta = any("filas" in registro["resultado"] for registro in traza)

	resultado_final = {
		"respuesta": respuesta,
		"consultas": traza,
		"verificado_por_consulta": verificado_por_consulta
	}
	if traza and traza[-1]["resultado"].get("error"):
		fallo = traza[-1]["resultado"]
		respuesta = fallo["respuesta"]
		if verificado_por_consulta:
			respuesta += " Los datos de consultas anteriores se conservan en el resultado JSON, pero no garantizan una respuesta completa."
		resultado_final.update(respuesta=respuesta, error=fallo["error"])
	elif errores_esquema and not verificado_por_consulta:
		resultado_final.update(
			respuesta="No fue posible consultar el esquema de la base de datos.",
			error=errores_esquema[-1]
		)
	elif not respuesta:
		logger.warning("El agente terminó sin respuesta visible.")
		if ultimo_mensaje:
			logger.debug(
				"Motivo de finalización: %s",
				ultimo_mensaje.response_metadata.get("done_reason", "Desconocido")
			)
		respuesta, error = respuesta_vacia()
		resultado_final.update(respuesta=respuesta, error=error)

	return resultado_final
