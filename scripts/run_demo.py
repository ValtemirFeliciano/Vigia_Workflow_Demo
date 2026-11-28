"""
Entrypoint CLI para executar o cenário completo de demonstração no terminal.
Uso: python scripts/run_demo.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from bot.demo_runner import DemoRunner  # noqa: E402


def main() -> None:
    print("=== Vigia Workflow Demo — Execução Inicial (7 Casos) ===")
    res = DemoRunner.executar_cenario()
    print("Contagens por pasta:", res["contagens"])
    for s in res["sites"]:
        print(f" - {s['site_id']:12s} | {s['operadora']:14s} | {s['etapa_esteira']:21s} | {s['estagio_portal']}")

    print("\n=== Avançando Ciclo (ELABORAR KIT) ===")
    res2 = DemoRunner.avancar_ciclo()
    print("Sites avançados:", res2["avancados"])
    print("Contagens finais:", res2["contagens"])


if __name__ == "__main__":
    main()
