"""Prueba de integración por lotes del analista comercial local.

Ejecutar desde la raíz: python pruebas/test_evaluar.py
No se ejecuta automáticamente con unittest discover.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config


def main():
	parser = argparse.ArgumentParser(description="Evaluación por lotes")
	parser.add_argument(
		"--archivo", type=Path, default=ROOT / "pruebas" / "preguntas.json"
	)
	parser.add_argument(
		"--modo", choices=["cadena", "agente", "ambos"], default="ambos"
	)
	parser.add_argument("--modelo", help="Modelo alternativo para el modo seleccionado")
	parser.add_argument("--limite", type=int)
	parser.add_argument("--timeout", type=int, default=300)
	parser.add_argument("--debug", action=argparse.BooleanOptionalAction, default=True)
	parser.add_argument("--db", type=Path, default=config.DB)
	a = parser.parse_args()
	if a.modo == "ambos" and a.modelo:
		parser.error("--modelo requiere elegir cadena o agente")
	if a.timeout <= 0 or (a.limite is not None and a.limite <= 0):
		parser.error("timeout y limite deben ser positivos")
	preguntas = json.loads(a.archivo.read_text(encoding="utf-8-sig"))[: a.limite]
	modos = ["cadena", "agente"] if a.modo == "ambos" else [a.modo]
	carpeta = (
		ROOT
		/ "resultados"
		/ "evaluaciones"
		/ datetime.now().strftime("%Y%m%d_%H%M%S_%f")
	)
	carpeta.mkdir(parents=True)
	resumen = []
	for modo in modos:
		modelo = a.modelo or (
			config.MODELO_CADENA if modo == "cadena" else config.MODELO_AGENTE
		)
		for i, caso in enumerate(preguntas, 1):
			print(
				f"[{modo} {i}/{len(preguntas)}] {caso['id']}: {caso['pregunta']}",
				flush=True,
			)
			comando = [
				sys.executable,
				str(ROOT / "cli.py"),
				"--debug" if a.debug else "--no-debug",
				"--db",
				str(a.db.resolve()),
				"consultar",
				"--modo",
				modo,
				"--modelo",
				modelo,
				"--pregunta",
				caso["pregunta"],
			]
			inicio = time.monotonic()
			registro = {**caso, "modo": modo, "modelo": modelo}
			try:
				proceso = subprocess.run(
					comando,
					cwd=ROOT,
					capture_output=True,
					text=True,
					encoding="utf-8",
					errors="replace",
					timeout=a.timeout,
					env={**os.environ, "PYTHONIOENCODING": "utf-8"},
				)
				registro.update(
					codigo_salida=proceso.returncode,
					stdout=proceso.stdout,
					stderr=proceso.stderr,
				)
				if proceso.returncode:
					registro["estado"] = "error_ejecucion"
				else:
					try:
						resultado = json.loads(proceso.stdout)
						registro["resultado"] = resultado
						if resultado.get("error"):
							registro["estado"] = "error_consulta"
						elif not resultado.get("respuesta"):
							registro["estado"] = "respuesta_vacia"
						else:
							registro["estado"] = "pendiente_validacion"
					except (ValueError, AttributeError):
						registro["estado"] = "salida_no_json"
			except subprocess.TimeoutExpired as exc:
				registro["estado"] = "timeout"
				for campo in ("stdout", "stderr"):
					valor = getattr(exc, campo) or ""
					registro[campo] = (
						valor.decode("utf-8", errors="replace")
						if isinstance(valor, bytes)
						else valor
					)
			except OSError as exc:
				registro.update(estado="error_ejecucion", stderr=str(exc))
			registro["segundos_lote"] = round(time.monotonic() - inicio, 2)
			nombre = f"{modo}_{caso['id']}.json"
			(carpeta / nombre).write_text(
				json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8"
			)
			resumen.append(
				{
					k: registro[k]
					for k in ("id", "modo", "modelo", "estado", "segundos_lote")
				}
				| {"archivo": nombre}
			)
			(carpeta / "resumen.json").write_text(
				json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8"
			)
			print(f"  {registro['estado']} | {registro['segundos_lote']} s", flush=True)
	print(f"Resultados: {carpeta}")


if __name__ == "__main__":
	main()
