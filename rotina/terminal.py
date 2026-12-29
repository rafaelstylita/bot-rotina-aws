"""A interface de terminal: lê uma linha, mostra a resposta. Sem regras aqui."""

import sys
from datetime import datetime
from pathlib import Path

from rotina.comandos import responder
from rotina.datas import FUSO
from rotina.formato import para_terminal, sem_formato
from rotina.repositorio_sqlite import RepositorioSQLite
from rotina.servico import Rotina

BANCO_PADRAO = Path(__file__).resolve().parent.parent / "rotina.db"


def main() -> None:
    caminho = sys.argv[1] if len(sys.argv) > 1 else BANCO_PADRAO
    repositorio = RepositorioSQLite(caminho)
    rotina = Rotina(repositorio)
    # Sem tela (saída em arquivo, por exemplo), os códigos de negrito só atrapalhariam.
    formatar = para_terminal if sys.stdout.isatty() else sem_formato
    print("Bot de rotina. /ajuda mostra os comandos, /sair encerra.")
    try:
        while (texto := input("\n> ")).strip().lower() != "/sair":
            print(formatar(responder(texto, rotina, datetime.now(FUSO)).texto))
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        repositorio.fechar()
