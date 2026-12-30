"""O contrato do banco: o que qualquer armazenamento precisa oferecer.

A lógica só conhece este contrato. SQLite e DynamoDB têm, cada um, uma classe
com estes mesmos métodos.
"""

from datetime import date, time
from typing import Protocol

from rotina.modelos import Habito, Item, Tarefa


class Repositorio(Protocol):
    def criar_habito(
        self, nome: str, virada: time, conta_sequencia: bool = False
    ) -> Habito: ...

    def criar_tarefa(self, nome: str, data: date | None) -> Tarefa: ...

    def buscar(self, item_id: int) -> Item | None: ...

    def listar_habitos(self) -> list[Habito]: ...

    def listar_tarefas_abertas(self) -> list[Tarefa]: ...

    def salvar(self, item: Item) -> None:
        """Atualiza um item que já existe. Pode trocar hábito por tarefa e vice-versa."""

    def apagar(self, item_id: int) -> None:
        """Apaga o item e, se for hábito, as conclusões dele."""

    def conclusoes(self, habito_id: int) -> set[date]: ...

    def marcar(self, habito_id: int, dia: date) -> None:
        """Registra a conclusão. Repetir o mesmo dia não duplica."""

    def desmarcar(self, habito_id: int, dia: date) -> None: ...
