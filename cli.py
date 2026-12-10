import argparse
import logging
import json
import time
from pathlib import Path
from datetime import datetime
import config

logger = logging.getLogger(__name__)


def configurar_logging(debug: bool):
	nivel = logging.DEBUG if debug else logging.INFO
	formatter = logging.Formatter(fmt=config.LOG_FORMAT, datefmt=config.LOG_DATE_FORMAT)
	handlers = []

	# Mostrar logs en la terminal.
	consola = logging.StreamHandler()
	consola.setLevel(nivel)
	consola.setFormatter(formatter)
	handlers.append(consola)

	# Guardar logs en un archivo por ejecución.
	archivo_log = None

	if config.GUARDAR_LOGS:
		config.LOGS.mkdir(parents=True, exist_ok=True)
		fecha = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
		archivo_log = config.LOGS / f"{fecha}.log"
		archivo = logging.FileHandler(archivo_log, encoding="utf-8")
		archivo.setLevel(nivel)
		archivo.setFormatter(formatter)
		handlers.append(archivo)

	# Configurar el logger principal.
	logging.basicConfig(level=nivel, handlers=handlers, force=True)

	# Reducir logs innecesarios de librerías externas.
	for nombre in ("httpx", "httpcore", "ollama", "langchain", "langgraph"):
		logging.getLogger(nombre).setLevel(logging.WARNING)
	if archivo_log:
		logger.info("Archivo de logs: %s", archivo_log.name)


def main():
	p = argparse.ArgumentParser(description="Analista comercial local")
	p.add_argument(
		"--debug",
		action=argparse.BooleanOptionalAction,
		default=config.DEBUG,
		help="Activa o desactiva el diagnóstico local",
	)
	p.add_argument("--db", type=Path, default=config.DB)
	s = p.add_subparsers(dest="accion", required=True)
	# Comando: cargar.
	c = s.add_parser("cargar")
	c.add_argument("--archivo", type=Path, required=True)
	# Comando: esquema.
	s.add_parser("esquema")
	# Comando: consultar.
	q = s.add_parser("consultar")
	q.add_argument("--modo", choices=["cadena", "agente"], default="cadena")
	q.add_argument("--modelo")
	q.add_argument("--pregunta", required=True)

	a = p.parse_args()

	configurar_logging(a.debug)

	logger.info("Inicio de ejecución")

	if a.accion == "cargar":
		from servicios.carga_datos import cargar
		logger.info("Cargando archivo: %s", a.archivo)
		inicio = time.monotonic()
		cargar(a.archivo, a.db)
		logger.info("Carga finalizada en %.2f segundos", time.monotonic() - inicio)
		return

	if a.accion == "esquema":
		from servicios.base_datos import esquema
		logger.info("Consultando esquema")
		print(esquema(a.db))
		return

	if a.modo == "cadena":
		from servicios.cadena_sql import consultar
		modelo = a.modelo or config.MODELO_CADENA

	else:
		from servicios.agente_sql import consultar
		modelo = a.modelo or config.MODELO_AGENTE

	logger.info(
		"Acción: %s | Modo: %s | Modelo: %s",
		a.accion,
		a.modo,
		modelo
	)

	logger.info("Pregunta: %s\n", a.pregunta)

	inicio = time.monotonic()
	try:
		r = consultar(a.db, modelo, a.pregunta)
	except Exception as exc:
		# Fallos inesperados (modelo no disponible, conexión, etc.).
		# Mantener una respuesta JSON incluso si no se obtuvo SQL.
		logger.exception("Error durante la consulta")
		r = {
			"respuesta": "No fue posible completar la consulta. Revisa la configuración, los datos y la disponibilidad del modelo.",
			"error": {"tipo": type(exc).__name__, "detalle": str(exc)}
		}
		if a.modo == "cadena":
			r.update(sql=None, resultado=None)
		else:
			r.update(consultas=[], verificado_por_consulta=False)
	segundos = round(time.monotonic() - inicio, 2)
	r.update(pregunta=a.pregunta, modelo=modelo, modo=a.modo, segundos=segundos)

	logger.info(
		"Respuesta final:\n%s\n",
		r.get("respuesta") or "[Respuesta vacía]"
	)

	logger.info(
		"Tiempo total: %.2f segundos",
		segundos
	)
	texto = json.dumps(r, ensure_ascii=False, indent=2)
	print(texto)
	dest = config.ROOT / "resultados"
	dest.mkdir(parents=True, exist_ok=True)
	fecha = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
	archivo_resultado = dest / f"{fecha}.json"
	archivo_resultado.write_text(texto, encoding="utf-8")
	logger.info("Resultado guardado en: %s", archivo_resultado.name)


if __name__ == "__main__":
	try:
		main()
	except Exception:
		logger.exception("Error durante la ejecución")
		raise
