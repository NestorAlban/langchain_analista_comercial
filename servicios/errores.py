"""Mensajes de error comunes para Chain y Agent."""

import sqlite3


def error_sql(exc):
	"""Separa el mensaje funcional del detalle técnico de una consulta fallida."""
	detalle = str(exc)
	codigo = getattr(exc, 'sqlite_errorcode', None)
	if codigo == sqlite3.SQLITE_INTERRUPT or detalle.lower() == 'interrupted':
		respuesta = (
			'No fue posible completar la consulta porque superó el tiempo máximo '
			'de ejecución. Intenta reformular la pregunta o solicitar un análisis más específico.'
		)
	elif codigo in (sqlite3.SQLITE_AUTH, sqlite3.SQLITE_PERM) or 'not authorized' in detalle.lower() or 'prohibited' in detalle.lower() or detalle in ('Solo se permite una consulta SELECT/CTE de lectura', 'Operación no permitida'):
		respuesta = 'No fue posible ejecutar la consulta debido a las restricciones de seguridad de la base de datos.'
	elif isinstance(exc, FileNotFoundError):
		respuesta = 'No se encontró la base de datos. Carga los datos antes de consultar.'
	else:
		respuesta = 'No fue posible obtener la información solicitada. Se produjo un error al validar o ejecutar la consulta.'
	return respuesta, {'tipo': type(exc).__name__, 'detalle': detalle}


def error_respuesta(exc):
	"""Conserva los datos obtenidos cuando falla la interpretación del modelo."""
	if type(exc).__name__ == 'GraphRecursionError':
		return (
			'El agente alcanzó su límite de pasos sin completar la consulta. Los datos recuperados, si existen, están disponibles en el resultado JSON.',
			{'tipo': type(exc).__name__, 'detalle': str(exc)}
		)
	return (
		'No fue posible generar una respuesta final. Los datos recuperados, si existen, están disponibles en el resultado JSON.',
		{'tipo': type(exc).__name__, 'detalle': str(exc)}
	)


def respuesta_vacia():
	return (
		'El modelo no generó una respuesta final visible. Revisa los datos recuperados en el resultado JSON, si están disponibles.',
		{'tipo': 'RespuestaVacia', 'detalle': 'El modelo terminó sin contenido visible.'}
	)


def texto_visible(contenido):
	"""Extrae texto visible de mensajes de texto o bloques de contenido."""
	if isinstance(contenido, str):
		return contenido.strip()
	if isinstance(contenido, list):
		return '\n'.join(
			bloque.strip() if isinstance(bloque, str) else bloque['text'].strip()
			for bloque in contenido
			if (isinstance(bloque, str) and bloque.strip())
			or (isinstance(bloque, dict) and bloque.get('type') == 'text'
				and isinstance(bloque.get('text'), str) and bloque['text'].strip())
		)
	return ''
