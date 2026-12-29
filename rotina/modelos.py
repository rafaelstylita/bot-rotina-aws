"""Os tipos de item da rotina. Não sabem nada de banco nem de interface."""

from dataclasses import dataclass
from datetime import date, datetime, time


class ErroRotina(Exception):
    """Erro esperado, com uma mensagem pronta para mostrar ao usuário."""


@dataclass(frozen=True)
class Habito:
    id: int
    nome: str
    virada: time = time(0)


@dataclass(frozen=True)
class Tarefa:
    id: int
    nome: str
    data: date | None = None
    concluida_em: datetime | None = None


Item = Habito | Tarefa
