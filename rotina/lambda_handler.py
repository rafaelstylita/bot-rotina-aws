"""A porta de entrada na AWS: mensagens do Telegram e avisos agendados."""

import base64
import hmac
import json
import logging
import os
from datetime import datetime
from functools import cache

import boto3
from botocore.config import Config

from rotina.avisos import PRIMEIRO_AVISO, montar_aviso
from rotina.comandos import (
    Resposta,
    confirmar,
    dia_curto,
    mostrar_conclusao,
    mostrar_lista,
    responder,
)
from rotina.datas import FUSO, data_local
from rotina.ia import InterpreteBedrock
from rotina.modelos import ErroRotina
from rotina.repositorio_dynamodb import RepositorioDynamoDB
from rotina.servico import Rotina
from rotina.telegram import (
    ErroTelegram,
    Telegram,
    ler_botao,
    montar_botoes,
    montar_botoes_de_apagar,
)

logging.getLogger().setLevel(logging.INFO)

_OK = {"statusCode": 200, "body": ""}
_NEGADO = {"statusCode": 403, "body": ""}


class Bot:
    """Liga o Telegram às regras. Recebe tudo pronto, para ser testado sem AWS."""

    def __init__(self, repositorio, telegram, dono: int, segredo: str, interpretar=None):
        self._repo = repositorio
        self._rotina = Rotina(repositorio)
        self._telegram = telegram
        self._dono = dono
        self._segredo = segredo
        self._interpretar = interpretar

    def avisar(self, agora: datetime) -> None:
        aviso = montar_aviso(self._rotina, agora)
        if aviso is None:
            return
        hoje = data_local(agora)
        primeiro = agora.astimezone(FUSO).hour == PRIMEIRO_AVISO
        titulo = f"{'☀️ Bom dia! Hoje' if primeiro else '⏰ Ainda falta'} · {dia_curto(hoje)}"
        self._telegram.enviar(
            self._dono, mostrar_lista(titulo, aviso, hoje), montar_botoes(aviso)
        )

    def receber(self, evento: dict, agora: datetime) -> dict:
        """Trata uma chamada do Telegram e devolve a resposta HTTP."""
        recebido = evento.get("headers", {}).get("x-telegram-bot-api-secret-token", "")
        if not hmac.compare_digest(recebido.encode(), self._segredo.encode()):
            return _NEGADO
        corpo = evento.get("body") or "{}"
        if evento.get("isBase64Encoded"):
            corpo = base64.b64decode(corpo)
        novidade = json.loads(corpo)
        conteudo = novidade.get("message") or novidade.get("callback_query")
        if not conteudo or conteudo.get("from", {}).get("id") != self._dono:
            return _OK
        if not self._repo.registrar_mensagem(novidade["update_id"], agora):
            return _OK
        # Responde 200 mesmo com erro: senão o Telegram repetiria a mesma mensagem.
        try:
            if "message" in novidade:
                self._tratar_mensagem(conteudo, agora)
            else:
                self._tratar_botao(conteudo, agora)
        except Exception:
            logging.exception("Falha ao tratar a mensagem")
            self._avisar_falha()
        return _OK

    def _tratar_mensagem(self, mensagem: dict, agora: datetime) -> None:
        if mensagem["chat"]["id"] != self._dono:
            return  # Mensagem em um grupo: o bot só conversa em particular.
        if "text" in mensagem:
            resposta = responder(mensagem["text"], self._rotina, agora, self._interpretar)
        else:
            resposta = Resposta("Por enquanto só entendo texto. Veja /ajuda.")
        botoes = montar_botoes(resposta.lista) if resposta.lista else []
        botoes += montar_botoes_de_apagar(resposta.apagar)
        self._telegram.enviar(self._dono, resposta.texto, botoes or None)

    def _tratar_botao(self, clique: dict, agora: datetime) -> None:
        try:
            acao, numero, dia = ler_botao(clique.get("data", ""))
            if acao == "apagar":
                texto = confirmar("🗑️ Apagado", self._rotina.apagar(numero))
            else:
                texto = mostrar_conclusao(self._rotina.concluir(numero, agora, dia))
        except ErroRotina as erro:
            texto = str(erro)
        except ValueError:
            texto = "Não reconheci esse botão. Veja /hoje."
        self._telegram.enviar(self._dono, texto)
        # Daqui em diante é só aparência: se falhar, a conclusão já está gravada.
        try:
            self._telegram.chamar("answerCallbackQuery", callback_query_id=clique["id"])
            self._tirar_botao(clique)
        except ErroTelegram as erro:
            logging.warning("Não atualizei o botão: %s", erro)

    def _tirar_botao(self, clique: dict) -> None:
        mensagem = clique.get("message") or {}
        teclado = mensagem.get("reply_markup", {}).get("inline_keyboard")
        if not teclado:
            return
        restantes = [
            linha for linha in teclado if linha[0].get("callback_data") != clique["data"]
        ]
        self._telegram.chamar(
            "editMessageReplyMarkup",
            chat_id=mensagem["chat"]["id"],
            message_id=mensagem["message_id"],
            reply_markup={"inline_keyboard": restantes},
        )

    def _avisar_falha(self) -> None:
        try:
            self._telegram.enviar(
                self._dono, "Algo deu errado aqui. Confira em /todas antes de repetir."
            )
        except ErroTelegram:
            logging.exception("Também não consegui avisar da falha")


@cache
def _montar_bot() -> Bot:
    """Montado uma vez e reaproveitado enquanto a AWS mantiver a função ativa."""
    nomes = [os.environ["PARAMETRO_TOKEN"], os.environ["PARAMETRO_SEGREDO"]]
    resposta = boto3.client("ssm").get_parameters(Names=nomes, WithDecryption=True)
    valores = {item["Name"]: item["Value"] for item in resposta["Parameters"]}
    bedrock = boto3.client(
        "bedrock-runtime",
        config=Config(connect_timeout=5, read_timeout=20, retries={"total_max_attempts": 2}),
    )
    return Bot(
        RepositorioDynamoDB(boto3.resource("dynamodb").Table(os.environ["TABELA"])),
        Telegram(valores[nomes[0]]),
        int(os.environ["DONO_ID"]),
        valores[nomes[1]],
        InterpreteBedrock(bedrock, os.environ["MODELO"]),
    )


def handler(evento: dict, contexto) -> dict | None:
    agora = datetime.now(FUSO)
    if evento.get("origem") == "agendamento":
        return _montar_bot().avisar(agora)
    return _montar_bot().receber(evento, agora)
