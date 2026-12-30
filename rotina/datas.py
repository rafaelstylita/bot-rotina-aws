"""Regras de tempo: dia do hábito, sequência e leitura de datas em texto.

Nada aqui consulta o relógio: "agora" e "hoje" sempre chegam por parâmetro.
"""

import re
import unicodedata
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from rotina.modelos import ErroRotina

FUSO = ZoneInfo("America/Sao_Paulo")
DIAS_DA_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")

_UM_DIA = timedelta(days=1)

_DATA = (
    r"(?P<data>hoje|depois\s+de\s+amanh[ãa]|amanh[ãa]"
    r"|(?:segunda|ter[çc]a|quarta|quinta|sexta)(?:[-\s]feira)?|s[áa]bado|domingo)"
)
# No fim, a preposição sai junto: "reunião na sexta" vira "reunião", e não "reunião na".
_DATA_NO_FIM = re.compile(
    rf"(?:^|[\s,]+)(?:(?:na|no|de|para|pra|at[ée])\s+)?{_DATA}[.!]?$", re.IGNORECASE
)
_DATA_NO_COMECO = re.compile(rf"^(?:(?:na|no)\s+)?{_DATA}[\s,:]+", re.IGNORECASE)
# "com sequência" sai de qualquer lugar; a palavra sozinha, só do fim ou antes do horário.
_SEQUENCIA = re.compile(
    r"[\s,]*\b(?:(?P<sem>sem)|com)\s+(?:a\s+)?sequ[êe]ncia\b|[\s,]*\bsequ[êe]ncia(?=$|\s+\d)",
    re.IGNORECASE,
)
_HORARIO_NO_FIM = re.compile(
    r"(?:^|\s+)(?:[àa]s\s+)?(?P<hora>\d{1,2})(?:h(?P<min1>\d{2})?|:(?P<min2>\d{2}))$",
    re.IGNORECASE,
)


def data_local(agora: datetime) -> date:
    return agora.astimezone(FUSO).date()


def dia_do_habito(agora: datetime, virada: time) -> date:
    """Diz a que dia pertence um hábito feito neste momento.

    Virada a partir do meio-dia antecipa o dia seguinte (às 21h já é amanhã).
    Virada antes do meio-dia prolonga o anterior (virada às 3h: 2h ainda é ontem).
    """
    local = agora.astimezone(FUSO)
    dia, hora = local.date(), local.time()
    if virada >= time(12):
        return dia + _UM_DIA if hora >= virada else dia
    return dia - _UM_DIA if hora < virada else dia


def calcular_sequencia(conclusoes: set[date], dia_atual: date) -> int:
    """Conta os dias seguidos até hoje, ou até ontem se hoje ainda está pendente."""
    dia = dia_atual if dia_atual in conclusoes else dia_atual - _UM_DIA
    total = 0
    while dia in conclusoes:
        total += 1
        dia -= _UM_DIA
    return total


def limpar(texto: str) -> str:
    """Junta espaços repetidos e padroniza a forma como os acentos são gravados."""
    return " ".join(unicodedata.normalize("NFC", texto).split())


def mesmo_nome(um: str, outro: str) -> bool:
    """Compara sem ligar para maiúsculas, acentos e espaços repetidos."""
    return _sem_acento(limpar(um).casefold()) == _sem_acento(limpar(outro).casefold())


def extrair_data(texto: str, hoje: date) -> tuple[str, date | None]:
    """Separa a data, no começo ou no fim, do resto do texto."""
    texto = limpar(texto)
    achado = _DATA_NO_FIM.search(texto) or _DATA_NO_COMECO.search(texto)
    if achado is None:
        return texto, None
    resto = texto[: achado.start()] + texto[achado.end() :]
    return resto.strip(), _resolver_data(achado["data"], hoje)


def extrair_virada(texto: str) -> tuple[str, time | None]:
    """Separa um horário no fim ("21h", "21h30", "21:30") do resto do texto."""
    texto = limpar(texto)
    achado = _HORARIO_NO_FIM.search(texto)
    if achado is None:
        return texto, None
    hora, minuto = int(achado["hora"]), int(achado["min1"] or achado["min2"] or 0)
    if hora > 23 or minuto > 59:
        raise ErroRotina("Horário inválido. Use algo entre 0h e 23h59.")
    return texto[: achado.start()], time(hora, minuto)


def extrair_sequencia(texto: str) -> tuple[str, bool | None]:
    """Separa "com sequência" ou "sem sequência" do texto. None se não disser nada."""
    texto = limpar(texto)
    achado = _SEQUENCIA.search(texto)
    if achado is None:
        return texto, None
    resto = texto[: achado.start()] + texto[achado.end() :]
    return limpar(resto), achado["sem"] is None


def _resolver_data(palavra: str, hoje: date) -> date:
    palavra = _sem_acento(palavra.lower())
    if palavra == "hoje":
        return hoje
    if palavra == "amanha":
        return hoje + _UM_DIA
    if palavra.startswith("depois"):
        return hoje + 2 * _UM_DIA
    alvo = next(
        numero for numero, nome in enumerate(DIAS_DA_SEMANA)
        if palavra.startswith(_sem_acento(nome))
    )
    # O mesmo dia da semana de hoje dá 0, que vira 7: a semana que vem.
    return hoje + timedelta(days=(alvo - hoje.weekday()) % 7 or 7)


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra))
