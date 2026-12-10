"""Pruebas locales de carga, seguridad y errores; no requieren Ollama."""

import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch

from openpyxl import Workbook
from servicios.carga_datos import cargar, ESQUEMA
from servicios.base_datos import ejecutar
from servicios.errores import error_sql, texto_visible


class TestLocal(unittest.TestCase):
	def setUp(self):
		self.temporal = tempfile.TemporaryDirectory()
		self.addCleanup(self.temporal.cleanup)
		self.db = Path(self.temporal.name) / 'ventas.db'
		archivo = self.db.with_suffix('.xlsx')
		wb = Workbook()
		wb.remove(wb.active)
		for tabla, campos in ESQUEMA.items():
			hoja = wb.create_sheet('FacturacionDocumentos' if tabla == 'FacturacionDocumento' else tabla)
			hoja.append([origen for _, origen, _ in campos])
		wb['Personal'].append([1, 'Nombre real', 1])
		wb['Articulo'].append([1, 'Artículo real', '01', '02', '03', '04'])
		wb['Cliente'].append([1, 'Cliente real', None, None, None, None, None, None])
		wb['FacturacionDocumentos'].append(['A1', '072300BA', 'F', '2024-01-01', 1, 1, 'USD', None, 1, 100, 100])
		wb['FacturacionDocumentos'].append(['A2', '00002', 'F', '2025-01-01', 2, 1, 'USD', None, 1, 150, 150])
		wb['FacturacionDetalle'].append(['A1', 1, 1, 'UN', 1, 100, 0, 0, 0, 0, 100, 100])
		wb['FacturacionDetalle'].append(['A2', 1, 1, 'UN', 1, 150, 0, 0, 0, 0, 150, 150])
		wb.save(archivo)
		wb.close()
		cargar(archivo, self.db)

	def test_carga(self):
		with closing(sqlite3.connect(self.db)) as c:
			self.assertEqual(c.execute('SELECT IdPedido FROM FacturacionDocumento ORDER BY IdSerieDocumento').fetchall(), [('072300BA',), ('00002',)])
			self.assertEqual(c.execute('SELECT RazonSocial FROM Cliente ORDER BY IdCliente').fetchall(), [('Cliente 1',), ('Cliente desconocido 2',)])
			self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])

	def test_autorizador_y_limites(self):
		# Aísla la barrera SQLite para comprobarla independientemente de SQLGlot.
		with patch('servicios.validacion_sql.validar'):
			resultado = ejecutar(self.db, 'SELECT COUNT(DISTINCT Cli.IdCliente) FROM FacturacionDocumento FacDoc JOIN Cliente Cli ON Cli.IdCliente = FacDoc.IdCliente')
			self.assertEqual(resultado['filas'], [(2,)])
			self.assertTrue(ejecutar(self.db, 'SELECT IdCliente FROM Cliente', limite=1)['truncado'])
			for sql in ('DELETE FROM Cliente', 'SELECT * FROM sqlite_master', 'ATTACH DATABASE \'x.db\' AS x'):
				with self.assertRaises(sqlite3.DatabaseError):
					ejecutar(self.db, sql)
			with self.assertRaises(sqlite3.OperationalError) as fallo:
				ejecutar(self.db, 'WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT SUM(x) FROM n', segundos=0)
			self.assertIn('tiempo máximo', error_sql(fallo.exception)[0])

	@unittest.skipUnless(importlib.util.find_spec('sqlglot'), 'SQLGlot no instalado')
	def test_validacion_sql(self):
		from servicios.validacion_sql import validar
		validar('SELECT COUNT(*) FROM Cliente')
		for sql in ('DELETE FROM Cliente', 'SELECT 1; SELECT 2', 'DROP TABLE Cliente'):
			with self.assertRaises(ValueError):
				validar(sql)

	def test_texto_visible(self):
		self.assertEqual(texto_visible('  respuesta  '), 'respuesta')
		self.assertEqual(texto_visible([{'type': 'reasoning', 'text': 'interno'}]), '')
		self.assertEqual(texto_visible([{'type': 'text', 'text': 'visible'}]), 'visible')


if __name__ == '__main__':
	unittest.main()
