import argparse
import json
import time
from pathlib import Path
from datetime import datetime
import config

def main():
	p=argparse.ArgumentParser(description='Analista comercial local')
	p.add_argument('--db',type=Path,default=config.DB)
	s=p.add_subparsers(dest='accion',required=True)
	c=s.add_parser('cargar')
	c.add_argument('--archivo',type=Path,required=True)
	s.add_parser('esquema')
	q=s.add_parser('consultar')
	q.add_argument('--modo',choices=['cadena','agente'],default='cadena')
	q.add_argument('--modelo')
	q.add_argument('--pregunta',required=True)
	a=p.parse_args()
	if a.accion=='cargar':
		from servicios.carga_datos import cargar
		cargar(a.archivo,a.db)
		return
	if a.accion=='esquema':
		from servicios.base_datos import esquema
		print(esquema(a.db))
		return
	if a.modo=='cadena':
		from servicios.cadena_sql import consultar
		modelo=a.modelo or config.MODELO_CADENA
	else:
		from servicios.agente_sql import consultar
		modelo=a.modelo or config.MODELO_AGENTE
	inicio=time.monotonic()
	r=consultar(a.db,modelo,a.pregunta)
	r.update(pregunta=a.pregunta,modelo=modelo,modo=a.modo,segundos=round(time.monotonic()-inicio,2))
	texto=json.dumps(r,ensure_ascii=False,indent=2)
	print(texto)
	dest=config.ROOT/'resultados'
	dest.mkdir(exist_ok=True)
	(dest/(datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')).write_text(texto,encoding='utf-8')

if __name__=='__main__':
	main()
