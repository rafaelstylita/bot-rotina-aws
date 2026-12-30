"""Configura o Telegram. Uso: python -m scripts.configurar_telegram token|id|webhook

token    guarda na AWS o token do @BotFather, sem mostrá-lo na tela
id       mostra o seu ID; antes, mande uma mensagem para o bot
webhook  liga o bot à função publicada na AWS
"""

import getpass
import secrets
import sys

import boto3

from rotina.telegram import Telegram
from scripts.aws import (
    PARAMETRO_SEGREDO,
    PARAMETRO_TOKEN,
    REGIAO,
    confirmar_conta,
    saidas_da_stack,
)

COMANDOS = {
    "hoje": "O que falta hoje",
    "semdata": "Só as tarefas sem data",
    "todas": "Hábitos, tarefas de cada dia e sem data",
    "tarefa": "Cria uma tarefa: /tarefa pagar boleto sexta",
    "habito": "Cria um hábito: /habito Duolingo",
    "concluir": "Conclui um item: /concluir 3",
    "desfazer": "Desfaz a conclusão: /desfazer 3",
    "editar": "Muda um item: /editar 3 amanhã",
    "sequencia": "Corrige os dias seguidos: /sequencia 3 10",
    "juntar": "Dois hábitos dividem a sequência: /juntar 2 3",
    "separar": "O hábito volta a ter sequência própria: /separar 3",
    "apagar": "Apaga um item de vez: /apagar 3",
    "ajuda": "Mostra a ajuda",
}


def guardar_token() -> None:
    confirmar_conta()
    token = getpass.getpass("Cole o token do @BotFather (não aparece na tela): ").strip()
    bot = Telegram(token).chamar("getMe")
    _guardar(PARAMETRO_TOKEN, token)
    _guardar(PARAMETRO_SEGREDO, secrets.token_urlsafe(32))
    print(f"Token de @{bot['username']} guardado.")


def mostrar_id() -> None:
    novidades = Telegram(_ler(PARAMETRO_TOKEN)).chamar("getUpdates")
    pessoas = {
        n["message"]["from"]["id"]: n["message"]["from"].get("first_name", "")
        for n in novidades
        if "message" in n
    }
    if not pessoas:
        sys.exit("Nenhuma mensagem encontrada. Mande um oi para o bot e tente de novo.")
    for numero, nome in pessoas.items():
        print(f"{numero}  {nome}")


def ligar_webhook() -> None:
    telegram = Telegram(_ler(PARAMETRO_TOKEN))
    telegram.chamar(
        "setWebhook",
        url=saidas_da_stack()["Url"],
        secret_token=_ler(PARAMETRO_SEGREDO),
        allowed_updates=["message", "callback_query"],
        max_connections=1,
        drop_pending_updates=True,
    )
    telegram.chamar(
        "setMyCommands",
        commands=[{"command": c, "description": d} for c, d in COMANDOS.items()],
    )
    print("Bot ligado. Mande /hoje para ele no Telegram.")


def _guardar(nome: str, valor: str) -> None:
    boto3.client("ssm", REGIAO).put_parameter(
        Name=nome, Value=valor, Type="SecureString", Overwrite=True
    )


def _ler(nome: str) -> str:
    resposta = boto3.client("ssm", REGIAO).get_parameter(Name=nome, WithDecryption=True)
    return resposta["Parameter"]["Value"]


if __name__ == "__main__":
    acoes = {"token": guardar_token, "id": mostrar_id, "webhook": ligar_webhook}
    if len(sys.argv) != 2 or sys.argv[1] not in acoes:
        sys.exit(__doc__)
    acoes[sys.argv[1]]()
