"""Primera barrera sintáctica; SQLite aplica una segunda barrera independiente."""
def validar(sql):
	import sqlglot
	from sqlglot import exp
	arboles = sqlglot.parse(sql,read='sqlite')
	if len(arboles)!=1 or not isinstance(arboles[0],exp.Query):
		raise ValueError('Solo se permite una consulta SELECT/CTE de lectura')
	for nodo in arboles[0].walk():
		if isinstance(nodo,(exp.DDL,exp.DML,exp.Command,exp.Pragma)):
			raise ValueError('Operación no permitida')
	return sql
