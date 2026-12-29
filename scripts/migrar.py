"""Copia o rotina.db para o DynamoDB. Uso: python -m scripts.migrar

O rotina.db não é alterado. Se a tabela já tiver itens, nada é copiado.
"""

import sys

import boto3

from rotina.modelos import Habito
from rotina.repositorio_dynamodb import RepositorioDynamoDB
from rotina.repositorio_sqlite import RepositorioSQLite
from rotina.terminal import BANCO_PADRAO
from scripts.aws import REGIAO, confirmar_conta, saidas_da_stack


def migrar(origem: RepositorioSQLite, destino: RepositorioDynamoDB) -> int:
    itens = origem.listar_tudo()
    conclusoes = {i.id: origem.conclusoes(i.id) for i in itens if isinstance(i, Habito)}
    destino.importar(itens, conclusoes, origem.ultimo_numero())
    return len(itens)


def main() -> None:
    if not BANCO_PADRAO.exists():
        sys.exit(f"Não achei {BANCO_PADRAO}.")
    confirmar_conta()
    tabela = boto3.resource("dynamodb", REGIAO).Table(saidas_da_stack()["Tabela"])
    origem = RepositorioSQLite(BANCO_PADRAO)
    try:
        print(f"{migrar(origem, RepositorioDynamoDB(tabela))} itens copiados.")
    except ValueError as erro:
        sys.exit(str(erro))
    finally:
        origem.fechar()


if __name__ == "__main__":
    main()
