
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime

# Pasta onde estão os scripts
PASTA = Path(__file__).resolve().parent

# Robôs na ordem de execução
ROBOS = [
    ("C6", "c6.py"),
    ("SAFRA", "safra.py"),
    ("FACTA", "facta.py"),
]


def executar():

    inicio = time.monotonic()

    print("\n" + "=" * 50)
    print("AUTOMAÇÃO DE RELATÓRIOS BANCÁRIOS")
    print("=" * 50)

    print(
        "Início:",
        datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    )

    # Verifica se todos os arquivos existem
    for nome, arquivo in ROBOS:

        caminho = PASTA / arquivo

        if not caminho.is_file():
            print(f"\nERRO: arquivo não encontrado: {arquivo}")
            print("Nenhum robô foi iniciado.")
            return 1

    # Executa um robô por vez
    for numero, (nome, arquivo) in enumerate(ROBOS, 1):

        print("\n" + "=" * 50)
        print(f"INICIANDO ROBÔ {numero}/3: {nome}")
        print("=" * 50, flush=True)

        caminho = PASTA / arquivo

        inicio_robo = time.monotonic()

        resultado = subprocess.run(
            [sys.executable, "-u", str(caminho)],
            cwd=str(PASTA),
            check=False
        )

        duracao = time.monotonic() - inicio_robo

        if resultado.returncode != 0:

            print("\n" + "=" * 50)
            print(f"ERRO NO ROBÔ: {nome}")
            print("=" * 50)

            print(f"Código do erro: {resultado.returncode}")
            print(f"Tempo: {duracao:.1f} segundos")

            print("\nAUTOMAÇÃO INTERROMPIDA!")
            print("Os próximos robôs não serão executados.")

            return resultado.returncode

        print("\n" + "=" * 50)
        print(f"ROBÔ {nome} FINALIZADO COM SUCESSO!")
        print(f"Tempo: {duracao:.1f} segundos")
        print("=" * 50, flush=True)

    tempo_total = time.monotonic() - inicio

    print("\n" + "=" * 50)
    print("TODOS OS ROBÔS FINALIZADOS!")
    print("=" * 50)

    print("C6: OK")
    print("SAFRA: OK")
    print("FACTA: OK")

    print(f"\nTempo total: {tempo_total:.1f} segundos")

    return 0


if __name__ == "__main__":

    try:
        sys.exit(executar())

    except KeyboardInterrupt:
        print("\nExecução interrompida pelo usuário.")
        sys.exit(130)
