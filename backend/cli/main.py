from __future__ import annotations
import sys

AYUDA = """\
Uso:
  python -m cli inspect --config <archivo.json>
  python -m cli run --config <archivo.json> [--output <ruta> | --output-dir <directorio>]
  python -m cli verify <directorio-o-índice>

Comandos:
  inspect                               Prepara e inspecciona las campañas seleccionadas, sin ejecutar.
  run                                   Ejecuta las campañas seleccionadas; no genera evidencia oficial.
  verify                                Verifica un índice V2 y sus archivos en modo de solo lectura.

Opciones de inspect:
  --config ARCHIVO                      Banco schema_version: 2 con parámetros científicos explícitos.

Opciones de run:
  --config ARCHIVO                      Banco schema_version: 2; E1, E2, E3 y/o sensibilidad E3.
  --output RUTA                         Directorio nuevo con un JSON por experimento, índices parciales inmutables e índice global final. El padre debe existir.
  --output-dir DIRECTORIO               No admitido para bancos V2. Use --output.
Opciones de verify:
  DIRECTORIO-O-ÍNDICE                   Publicación sin escritores activos. Emite JSON.
                                        0 si la publicación documental está completa, 1 si no, 2 por uso inválido.
Ayuda:
  -h, --help                            Muestra esta ayuda.

Otras entradas:
  python -m development.cli --help
"""

def main(argv: list[str] | None = None) -> int:
    """Ejecuta la consola y devuelve el código de salida."""
    argumentos = list(sys.argv[1:] if argv is None else argv)
    if not argumentos:
        print(AYUDA, end="")
        return 2
    if argumentos[0] in {"-h", "--help", "help"}:
        print(AYUDA, end="")
        return 0
    comando = argumentos[0]
    if comando == "inspect":
        from cli.bank import comando_banco
        return comando_banco(argumentos[1:], ayuda=AYUDA, comando="inspect")
    if comando == "run":
        from cli.bank import comando_banco
        return comando_banco(argumentos[1:], ayuda=AYUDA, comando="run")
    if comando == "verify":
        return comando_verificar(argumentos[1:])
    print(f"comando desconocido: {comando}", file=sys.stderr)
    print(AYUDA, end="", file=sys.stderr)
    return 2


def comando_verificar(argumentos: list[str]) -> int:
    if argumentos in (["-h"], ["--help"]):
        print(AYUDA, end="")
        return 0
    if len(argumentos) != 1 or not argumentos[0].strip() or argumentos[0].startswith("-"):
        print("verify requiere una ruta a un directorio o índice del banco V2", file=sys.stderr)
        return 2

    import json
    from pathlib import Path
    from experiments.experiment_bank_run_index import verify_bank_run_index

    informe = verify_bank_run_index(Path(argumentos[0]))
    print(json.dumps(informe, indent=2))
    return 0 if informe["set_publication"] == "complete" else 1
