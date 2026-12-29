"""Conversa com a API do Telegram. Sem regras do bot aqui."""

import json
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from rotina.formato import para_html
from rotina.servico import Lista

_LIMITE_DO_TEXTO = 4000  # O Telegram aceita até 4096 caracteres por mensagem.
_LIMITE_DE_BOTOES = 50


class ErroTelegram(Exception):
    pass


class Telegram:
    def __init__(self, token: str):
        self._url = f"https://api.telegram.org/bot{token}/"

    def chamar(self, metodo: str, **dados):
        pedido = Request(
            self._url + metodo,
            data=json.dumps(dados).encode(),
            headers={"Content-Type": "application/json"},
        )
        # "from None" evita levar para os logs detalhes do pedido, que contém o token.
        try:
            with urlopen(pedido, timeout=10) as resposta:
                return json.load(resposta)["result"]
        except HTTPError as erro:
            raise ErroTelegram(f"{metodo}: o Telegram respondeu {erro.code}") from None
        except (URLError, TimeoutError):
            raise ErroTelegram(f"{metodo}: sem conexão com o Telegram") from None

    def enviar(self, chat_id: int, texto: str, botoes: list | None = None) -> None:
        partes = _dividir(texto)
        for parte in partes[:-1]:
            self._enviar_parte(chat_id, parte)
        extra = {"reply_markup": {"inline_keyboard": botoes}} if botoes else {}
        self._enviar_parte(chat_id, partes[-1], **extra)

    def _enviar_parte(self, chat_id: int, texto: str, **extra) -> None:
        self.chamar(
            "sendMessage", chat_id=chat_id, text=para_html(texto), parse_mode="HTML", **extra
        )


def montar_botoes(lista: Lista) -> list:
    """Um botão ✅ por item. O do hábito leva o dia a que ele se refere."""
    itens = [(s.habito, f"feito:{s.habito.id}:{s.dia}") for s in lista.habitos]
    itens += [(tarefa, f"feito:{tarefa.id}") for tarefa in lista.tarefas]
    return [
        [{"text": f"✅ {item.nome}"[:60], "callback_data": dados}]
        for item, dados in itens[:_LIMITE_DE_BOTOES]
    ]


def ler_botao(dados: str) -> tuple[int, date | None]:
    """Lê o que montar_botoes gravou. Lança ValueError se não reconhecer."""
    acao, numero, *dia = dados.split(":")
    if acao != "feito" or len(dia) > 1:
        raise ValueError(f"Botão desconhecido: {dados}")
    return int(numero), date.fromisoformat(dia[0]) if dia else None


def _dividir(texto: str) -> list[str]:
    partes = []
    while len(texto) > _LIMITE_DO_TEXTO:
        corte = texto.rfind("\n", 1, _LIMITE_DO_TEXTO)
        corte = corte if corte > 0 else _LIMITE_DO_TEXTO
        partes.append(texto[:corte])
        texto = texto[corte:].lstrip("\n")
    return [*partes, texto]
