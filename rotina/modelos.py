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
    # Hábitos com o mesmo grupo dividem a sequência. O valor é o número de um deles.
    grupo: int | None = None
    # Só mostra a sequência de dias quem foi criado com a palavra "sequência".
    conta_sequencia: bool = False


@dataclass(frozen=True)
class Tarefa:
    id: int
    nome: str
    data: date | None = None
    concluida_em: datetime | None = None


Item = Habito | Tarefa
