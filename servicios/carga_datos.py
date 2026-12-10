"""Importación atómica: conserva relaciones, anonimiza nombres y verifica integridad."""
import sqlite3
from pathlib import Path
from datetime import datetime, date
from openpyxl import load_workbook

# Nombre final, columna de origen, tipo de conversión.
ESQUEMA = {
	'Personal': [('IdPersonal','IdPersonal','int'),('Nombre','NombreAbv','personal'),('FlagActivo','FlagActivo','bool')],
	'Articulo': [('IdArticulo','IdArticulo','int'),('Nombre','Nombre','articulo'), *[(x,x,'code') for x in ('IdLinea','IdGrupo','IdTipo','IdFamilia')]],
	'Cliente': [('IdCliente','IdCliente','int'),('RazonSocial','RazonSocial','cliente'),('Clase','Clase','text'),('Estado','Estado','text'),('FechaRegistro','FechaRegistro','date'),('CodRubro','CodRubro','code'),('NombreRubro','NombreRubro','text'),('SituacionCliente','SituacionCliente','text')],
	'FacturacionDocumento': [('IdSerieDocumento','IdSerieDocumento','text'),('IdPedido','IdPedidoCipsa','TEXT'),('IdTipoDocumento','IdTipoDocumento','text'),('FechaDocumento','FechaDocumento','date'),('IdCliente','IdCliente','int'),('IdPersonal','IdPersonal','int'),('Moneda','Moneda','text'),('TipoDocumentoReferencia','TipoDocumentoReferencia','text'),('SignoFacturacion','SignoFacturacion','int'),('MontoOriginal','MontoOriginal','real'),('MontoUSD','MontoUSD','real')],
	'FacturacionDetalle': [('IdSerieDocumento','IdSerieDocumento','text'),('IdArticulo','IdArticulo','int'),('Cantidad','Cantidad','real'),('UM','UM','text'),('FactorUM','FactorUM','real'),('PrecioUnitarioOriginal','PrecioUnitarioOriginal','real'),('TasaImpuesto','TasaImpuesto','real'),('TasaDescuento1','TasaDescuento1','real'),('TasaDescuento2','TasaDescuento2','real'),('FlagGratuidad','FlagGratuidad','bool'),('MontoLineaOriginal','MontoLineaOriginal','real'),('MontoLineaUSD','MontoLineaUSD','real')]
}
DDL = '''
CREATE TABLE Personal(IdPersonal INTEGER PRIMARY KEY, Nombre TEXT NOT NULL, FlagActivo INTEGER CHECK(FlagActivo IN (0,1)));
CREATE TABLE Articulo(IdArticulo INTEGER PRIMARY KEY, Nombre TEXT NOT NULL, IdLinea TEXT, IdGrupo TEXT, IdTipo TEXT, IdFamilia TEXT);
CREATE TABLE Cliente(IdCliente INTEGER PRIMARY KEY, RazonSocial TEXT NOT NULL, Clase TEXT, Estado TEXT, FechaRegistro TEXT, CodRubro TEXT, NombreRubro TEXT, SituacionCliente TEXT);
CREATE TABLE FacturacionDocumento(IdSerieDocumento TEXT PRIMARY KEY NOT NULL, IdPedido TEXT, IdTipoDocumento TEXT, FechaDocumento TEXT NOT NULL, IdCliente INTEGER NOT NULL REFERENCES Cliente, IdPersonal INTEGER REFERENCES Personal, Moneda TEXT, TipoDocumentoReferencia TEXT, SignoFacturacion INTEGER NOT NULL CHECK(SignoFacturacion IN (-1,0,1)), MontoOriginal REAL, MontoUSD REAL NOT NULL);
CREATE TABLE FacturacionDetalle(IdDetalle INTEGER PRIMARY KEY, IdSerieDocumento TEXT NOT NULL REFERENCES FacturacionDocumento, IdArticulo INTEGER NOT NULL REFERENCES Articulo, Cantidad REAL, UM TEXT, FactorUM REAL, PrecioUnitarioOriginal REAL, TasaImpuesto REAL, TasaDescuento1 REAL, TasaDescuento2 REAL, FlagGratuidad INTEGER CHECK(FlagGratuidad IN (0,1)), MontoLineaOriginal REAL, MontoLineaUSD REAL NOT NULL);
CREATE INDEX ix_documento_fecha ON FacturacionDocumento(FechaDocumento);
CREATE INDEX ix_documento_cliente ON FacturacionDocumento(IdCliente);
CREATE INDEX ix_documento_personal ON FacturacionDocumento(IdPersonal);
CREATE INDEX ix_detalle_documento ON FacturacionDetalle(IdSerieDocumento);
CREATE INDEX ix_detalle_articulo ON FacturacionDetalle(IdArticulo);
'''

def completar_referencia(conn, tabla, campo_id, id_registro):
	"""Crea un registro provisional si no existe en el maestro."""

	configuracion = {
		"Cliente": ("IdCliente", "RazonSocial", "Cliente"),
		"Personal": ("IdPersonal", "Nombre", "Personal"),
		"Articulo": ("IdArticulo", "Nombre", "Articulo"),
	}

	if tabla not in configuracion:
		raise ValueError(f"Tabla no permitida: {tabla}")

	pk, campo_nombre, prefijo = configuracion[tabla]
	if campo_id != pk:
		raise ValueError(f"Campo no permitido: {campo_id}")

	if id_registro is None:
		return False

	cursor = conn.execute(
		f"""
		INSERT INTO {tabla} ({pk}, {campo_nombre})
		VALUES (?, ?)
		ON CONFLICT ({pk}) DO NOTHING
		""",
		(id_registro, f"{prefijo} desconocido {id_registro}")
	)

	if cursor.rowcount > 0:
		print(f"[ADVERTENCIA] {tabla} faltante: {id_registro}")
		return True

	return False

def convertir(v, tipo, identificador):
	if tipo in ('personal','articulo','cliente'):
		return f'{tipo.capitalize()} {identificador}'
	if v is None or (isinstance(v,str) and not v.strip()):
		return None
	if tipo == 'int':
		n = int(v)
		if float(v) != n:
			raise ValueError('entero no válido')
		return n
	if tipo == 'real':
		import math
		n = float(v)
		if not math.isfinite(n):
			raise ValueError('importe no finito')
		return n
	if tipo == 'bool':
		val = str(v).strip().lower()
		if val in ('true','1','1.0','sí','si'):
			return 1
		if val in ('false','0','0.0','no'):
			return 0
		raise ValueError('booleano no válido')
	if tipo == 'date':
		if isinstance(v,date):
			return v.strftime('%Y-%m-%d')
		for fmt in ('%d/%m/%Y','%Y-%m-%d'):
			try:
				return datetime.strptime(str(v).strip(),fmt).date().isoformat()
			except ValueError:
				pass
		raise ValueError('fecha no válida')
	return str(v).strip()

def cargar(archivo: Path, destino: Path):
	"""Si falla una fila, no reemplaza la base anterior. No deduplica ventas silenciosamente."""
	destino.parent.mkdir(parents=True,exist_ok=True)
	tmp = destino.with_suffix('.tmp.db')
	if tmp.exists():
		tmp.unlink()
	wb = load_workbook(archivo, read_only=True, data_only=True)
	conn = sqlite3.connect(tmp)
	try:
		conn.execute('PRAGMA foreign_keys=ON')
		conn.executescript(DDL)
		for tabla, campos in ESQUEMA.items():
			hoja = 'FacturacionDocumentos' if tabla == 'FacturacionDocumento' else tabla
			filas = wb[hoja].iter_rows(values_only=True)
			cab = [str(x).strip() for x in next(filas)]
			indices = [cab.index(origen) for _,origen,_ in campos]
			cols = ','.join(c[0] for c in campos)
			sql = f'INSERT INTO {tabla} ({cols}) VALUES ({",".join("?" for _ in campos)})'
			n = 0
			for num, fila in enumerate(filas,2):
				if all(v is None for v in fila):
					continue
				try:
					values = [convertir(fila[i],tipo,fila[indices[0]]) for i,(_,_,tipo) in zip(indices,campos)]
					if values[0] is None:
						raise ValueError('identificador vacío')
					if (hoja == "FacturacionDocumentos" and num == 167):
						print(fila)
					if hoja == "FacturacionDocumentos":
						completar_referencia(
							conn, "Cliente", "IdCliente", values[4]
						)

						completar_referencia(
							conn, "Personal", "IdPersonal", values[5]
						)
					conn.execute(sql,values)
				except Exception as exc:
					raise ValueError(f'{hoja}, fila {num}: {exc}') from exc
				n += 1
			print(f'{tabla}: {n:,} filas')
		conn.commit()
		print('Periodo:',conn.execute('SELECT MIN(FechaDocumento),MAX(FechaDocumento) FROM FacturacionDocumento').fetchone())
		print('Signos:',conn.execute('SELECT SignoFacturacion,COUNT(*) FROM FacturacionDocumento GROUP BY 1').fetchall())
		print('Montos negativos (cabecera, detalle):',conn.execute('SELECT (SELECT COUNT(*) FROM FacturacionDocumento WHERE MontoUSD<0),(SELECT COUNT(*) FROM FacturacionDetalle WHERE MontoLineaUSD<0)').fetchone())
	finally:
		conn.close()
		wb.close()
	# Solo se llega aquí si toda la carga terminó correctamente.
	tmp.replace(destino)
