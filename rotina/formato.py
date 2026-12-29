"""Negrito sem depender de onde o texto aparece.

As mensagens usam duas marcas invisíveis; cada interface troca pelas suas.
"""

import html
import re

_INICIO, _FIM = "\x02", "\x03"
_TRECHO = re.compile(f"{_INICIO}([^{_INICIO}{_FIM}\n]*){_FIM}")


def negrito(texto: str) -> str:
    return f"{_INICIO}{texto}{_FIM}"


def para_html(texto: str) -> str:
    """Para o Telegram. Escapa o que o usuário escreveu, como "<" e "&"."""
    return _trocar(html.escape(texto, quote=False), r"<b>\1</b>")


def para_terminal(texto: str) -> str:
    return _trocar(texto, "\033[1m\\1\033[0m")


def sem_formato(texto: str) -> str:
    return _trocar(texto, r"\1")


def _trocar(texto: str, modelo: str) -> str:
    # Marcas sem par não podem sobrar: o Telegram recusaria a mensagem inteira.
    return re.sub(f"[{_INICIO}{_FIM}]", "", _TRECHO.sub(modelo, texto))
