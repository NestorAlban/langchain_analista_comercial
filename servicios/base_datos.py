"""Acceso de lectura, límite de tiempo y de filas. Sin acceso SQL a producción."""
import sqlite3
import time
from pathlib import Path

TABLAS = ('Personal','Articulo','Cliente','FacturacionDocumento','FacturacionDetalle')

def conectar(db: Path):
	if not db.is_file():
		raise FileNotFoundError(f'No existe {db}; ejecuta cargar primero')
	conn = sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
	conn.execute('PRAGMA query_only=ON')
	return conn

def esquema(db):
	from contextlib import closing
	with closing(conectar(db)) as c:
		return '\n'.join(x[0] for x in c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL ORDER BY name"))

def ejecutar(db, sql, limite=100, segundos=10):
	from servicios.validacion_sql import validar
	from contextlib import closing
	validar(sql)
	with closing(conectar(db)) as c:
		permitidas = {t.lower() for t in TABLAS}
		def autorizar(accion,a,b,base,origen):
			if accion == sqlite3.SQLITE_READ:
				return sqlite3.SQLITE_OK if base=='main' and a.lower() in permitidas else sqlite3.SQLITE_DENY
			if accion in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_RECURSIVE):
				return sqlite3.SQLITE_OK
			if accion == sqlite3.SQLITE_FUNCTION and (b or '').lower() in {'sum','avg','min','max','count','round','abs','coalesce','ifnull','nullif','strftime','date','datetime','julianday','substr','lower','upper','trim','length','row_number','rank','dense_rank','lag','lead','total','cast','like','glob','printf','replace','instr','typeof','concat','group_concat'}:
				return sqlite3.SQLITE_OK
			return sqlite3.SQLITE_DENY
		c.set_authorizer(autorizar)
		fin = time.monotonic()+segundos
		c.set_progress_handler(lambda: int(time.monotonic()>fin),1000)
		cur = c.execute(sql)
		rows = cur.fetchmany(limite+1)
		return {'columnas':[x[0] for x in cur.description], 'filas':rows[:limite], 'truncado':len(rows)>limite}
