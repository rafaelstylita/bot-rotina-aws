"""As regras do bot. Não conhece SQLite, terminal nem Telegram."""

from dataclasses import dataclass, replace
from datetime import date, datetime, time

from rotina.datas import (
    calcular_sequencia,
    data_local,
    dia_do_habito,
    extrair_data,
    extrair_virada,
    limpar,
)
from rotina.modelos import ErroRotina, Habito, Item, Tarefa
from rotina.repositorio import Repositorio


@dataclass(frozen=True)
class SituacaoHabito:
    """Um hábito visto em um momento: a que dia ele pertence e como está."""

    habito: Habito
    dia: date
    feito: bool
    sequencia: int


@dataclass(frozen=True)
class Lista:
    habitos: list[SituacaoHabito]
    tarefas: list[Tarefa]


class Rotina:
    def __init__(self, repositorio: Repositorio):
        self._repo = repositorio

    def criar_tarefa(self, texto: str, agora: datetime) -> Tarefa:
        nome, data = extrair_data(texto, data_local(agora))
        if not nome:
            raise ErroRotina("Faltou dizer qual é a tarefa. Ex.: pagar boleto amanhã")
        return self._repo.criar_tarefa(nome, data)

    def criar_habito(self, texto: str) -> Habito:
        nome, virada = extrair_virada(texto)
        if not nome:
            raise ErroRotina("Faltou o nome do hábito. Ex.: /habito Duolingo inglês")
        return self._repo.criar_habito(nome, virada or time(0))

    def pendentes(self, agora: datetime) -> Lista:
        """O que falta hoje: hábitos não feitos e tarefas sem data ou com data até hoje."""
        hoje = data_local(agora)
        tudo = self.todas(agora)
        return Lista(
            [situacao for situacao in tudo.habitos if not situacao.feito],
            [tarefa for tarefa in tudo.tarefas if tarefa.data is None or tarefa.data <= hoje],
        )

    def todas(self, agora: datetime) -> Lista:
        """Todos os hábitos e todas as tarefas abertas; as sem data ficam no fim."""
        tarefas = self._repo.listar_tarefas_abertas()
        tarefas.sort(key=lambda tarefa: (tarefa.data or date.max, tarefa.id))
        habitos = [self._situacao(habito, agora) for habito in self._repo.listar_habitos()]
        return Lista(habitos, tarefas)

    def concluir(self, item_id: int, agora: datetime) -> SituacaoHabito | Tarefa:
        item = self._buscar(item_id)
        if isinstance(item, Habito):
            if self._situacao(item, agora).feito:
                raise ErroRotina(f'"{item.nome}" já estava feito.')
            self._repo.marcar(item.id, dia_do_habito(agora, item.virada))
            return self._situacao(item, agora)
        if item.concluida_em:
            raise ErroRotina(f'"{item.nome}" já estava concluída.')
        return self._salvar(replace(item, concluida_em=agora))

    def desfazer(self, item_id: int, agora: datetime) -> SituacaoHabito | Tarefa:
        """Reabre a tarefa ou desmarca o hábito no dia atual dele."""
        item = self._buscar(item_id)
        if isinstance(item, Habito):
            if not self._situacao(item, agora).feito:
                raise ErroRotina(f'"{item.nome}" ainda não foi feito no dia atual.')
            self._repo.desmarcar(item.id, dia_do_habito(agora, item.virada))
            return self._situacao(item, agora)
        if not item.concluida_em:
            raise ErroRotina(f'"{item.nome}" ainda está aberta.')
        return self._salvar(replace(item, concluida_em=None))

    def editar(self, item_id: int, texto: str, agora: datetime) -> Item:
        """Muda só o que veio no texto: o nome, a data (ou a virada) ou os dois."""
        item = self._buscar(item_id)
        if not limpar(texto):
            raise ErroRotina("Faltou o novo texto. Ex.: /editar 3 pagar boleto sexta")
        if isinstance(item, Habito):
            nome, virada = extrair_virada(texto)
            nova_virada = item.virada if virada is None else virada
            return self._salvar(replace(item, nome=nome or item.nome, virada=nova_virada))
        if limpar(texto).lower() == "sem data":
            return self._salvar(replace(item, data=None))
        nome, data = extrair_data(texto, data_local(agora))
        return self._salvar(replace(item, nome=nome or item.nome, data=data or item.data))

    def apagar(self, item_id: int) -> Item:
        item = self._buscar(item_id)
        self._repo.apagar(item_id)
        return item

    def _buscar(self, item_id: int) -> Item:
        item = self._repo.buscar(item_id)
        if item is None:
            raise ErroRotina(f"Não achei o item {item_id}. Veja os números em /todas.")
        return item

    def _salvar(self, item: Item) -> Item:
        self._repo.salvar(item)
        return item

    def _situacao(self, habito: Habito, agora: datetime) -> SituacaoHabito:
        dia = dia_do_habito(agora, habito.virada)
        conclusoes = self._repo.conclusoes(habito.id)
        return SituacaoHabito(
            habito, dia, dia in conclusoes, calcular_sequencia(conclusoes, dia)
        )
