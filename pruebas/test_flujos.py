"""Comprueba el manejo de errores con modelos y herramientas simulados."""

import sqlite3
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from servicios import cadena_sql, agente_sql


RESULTADO = {'columnas': ['Total'], 'filas': [(150,)], 'truncado': False}
SQL = 'SELECT SUM(MontoUSD) FROM FacturacionDocumento'


def modulo(nombre, **atributos):
	m = ModuleType(nombre)
	m.__dict__.update(atributos)
	return m


class Componente:
	"""Sustituto mínimo de LCEL para probar el flujo de Python sin un LLM."""

	def __init__(self, salida=None):
		self.salida = salida

	def __or__(self, otro):
		return self

	def invoke(self, parametros):
		if isinstance(self.salida, Exception):
			raise self.salida
		return self.salida


class TestFlujos(unittest.TestCase):
	def cadena(self, resultado_sql, respuesta_final):
		class Prompt:
			@staticmethod
			def from_messages(mensajes):
				return Componente(SimpleNamespace(content=SQL, response_metadata={}))

			@staticmethod
			def from_template(plantilla):
				return Componente(respuesta_final)

		class Parser:
			def invoke(self, mensaje):
				return mensaje.content

		modulos = {
			'langchain_ollama': modulo('langchain_ollama', ChatOllama=lambda **kw: Componente()),
			'langchain_core.prompts': modulo('langchain_core.prompts', ChatPromptTemplate=Prompt),
			'langchain_core.output_parsers': modulo('langchain_core.output_parsers', StrOutputParser=Parser),
			'sqlglot.errors': modulo('sqlglot.errors', SqlglotError=type('SqlglotError', (Exception,), {}))
		}
		with patch.dict(sys.modules, modulos), patch.object(cadena_sql, 'esquema', return_value='DDL'), patch.object(cadena_sql, 'LOG_PROMPTS', False), patch.object(cadena_sql, 'ejecutar') as ejecutar:
			if isinstance(resultado_sql, Exception):
				ejecutar.side_effect = resultado_sql
			else:
				ejecutar.return_value = resultado_sql
			return cadena_sql.consultar(Path('ventas.db'), 'modelo', 'Pregunta')

	def agente(self, resultados_sql, respuesta_final):
		def crear_agente(llm, tools, system_prompt):
			def invocar(parametros, config):
				for _ in resultados_sql:
					tools[2](SQL)
				if isinstance(respuesta_final, Exception):
					raise respuesta_final
				return {'messages': [SimpleNamespace(type='ai', content=respuesta_final, tool_calls=[], response_metadata={})]}
			return SimpleNamespace(invoke=invocar)

		modulos = {
			'langchain.agents': modulo('langchain.agents', create_agent=crear_agente),
			'langchain_core.tools': modulo('langchain_core.tools', tool=lambda f: f),
			'langchain_ollama': modulo('langchain_ollama', ChatOllama=lambda **kw: Componente())
		}
		with patch.dict(sys.modules, modulos), patch.object(agente_sql, 'ejecutar', side_effect=resultados_sql):
			return agente_sql.consultar(Path('ventas.db'), 'modelo', 'Pregunta')

	def test_cadena_timeout(self):
		r = self.cadena(sqlite3.OperationalError('interrupted'), 'No debe utilizarse')
		self.assertIsNone(r['resultado'])
		self.assertEqual(r['sql'], SQL)
		self.assertIn('tiempo máximo', r['respuesta'])
		self.assertEqual(r['error']['tipo'], 'OperationalError')

	def test_cadena_fallo_respuesta(self):
		r = self.cadena(RESULTADO, RuntimeError('Modelo desconectado'))
		self.assertEqual(r['resultado'], RESULTADO)
		self.assertTrue(r['respuesta'])
		self.assertIn('error', r)

	def test_cadena_exitosa(self):
		r = self.cadena(RESULTADO, 'El total es 150.')
		self.assertEqual(r['respuesta'], 'El total es 150.')
		self.assertNotIn('error', r)

	def test_agente_error_sin_recuperar(self):
		r = self.agente([sqlite3.OperationalError('interrupted')], 'Respuesta sin respaldo')
		self.assertIn('error', r)
		self.assertIn('tiempo máximo', r['respuesta'])
		self.assertFalse(r['verificado_por_consulta'])
		self.assertEqual(r['consultas'][0]['resultado']['error']['detalle'], 'interrupted')

	def test_agente_reintento_exitoso(self):
		r = self.agente([sqlite3.OperationalError('interrupted'), RESULTADO], 'El total es 150.')
		self.assertNotIn('error', r)
		self.assertTrue(r['verificado_por_consulta'])
		self.assertEqual(len(r['consultas']), 2)

	def test_agente_conserva_datos_si_falla(self):
		r = self.agente([RESULTADO], RuntimeError('Agente interrumpido'))
		self.assertIn('error', r)
		self.assertEqual(r['consultas'][0]['resultado'], RESULTADO)
		self.assertTrue(r['respuesta'])

	def test_agente_respuesta_vacia(self):
		r = self.agente([RESULTADO], '  ')
		self.assertEqual(r['error']['tipo'], 'RespuestaVacia')
		self.assertEqual(r['consultas'][0]['resultado'], RESULTADO)

	def test_agente_fallo_despues_de_exito(self):
		r = self.agente([RESULTADO, sqlite3.OperationalError('interrupted')], 'Respuesta parcial')
		self.assertIn('error', r)
		self.assertEqual(r['consultas'][0]['resultado'], RESULTADO)
		self.assertTrue(r['verificado_por_consulta'])


if __name__ == '__main__':
	unittest.main()
