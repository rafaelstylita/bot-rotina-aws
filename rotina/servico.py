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
    mesmo_nome,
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
        return self.criar_tarefa_com_data(nome, data)

    def criar_tarefa_com_data(self, nome: str, data: date | None) -> Tarefa:
        """Cria a tarefa quando o nome e a data já chegam separados."""
        if not limpar(nome):
            raise ErroRotina("Faltou dizer qual é a tarefa.")
        for tarefa in self._repo.listar_tarefas_abertas():
            if tarefa.data == data and mesmo_nome(tarefa.nome, nome):
                raise ErroRotina(
                    f'Você já tem "{tarefa.nome}" para esse dia: é o item {tarefa.id}. '
                    "Não criei outra."
                )
        return self._repo.criar_tarefa(limpar(nome), data)

    def criar_habito(self, texto: str) -> Habito:
        nome, virada = extrair_virada(texto)
        if not nome:
            raise ErroRotina("Faltou o nome do hábito. Ex.: /habito Duolingo inglês")
        return self.criar_habito_com_virada(nome, virada)

    def criar_habito_com_virada(self, nome: str, virada: time | None) -> Habito:
        if not limpar(nome):
            raise ErroRotina("Faltou o nome do hábito.")
        for habito in self._repo.listar_habitos():
            if mesmo_nome(habito.nome, nome):
                raise ErroRotina(
                    f'Você já tem o hábito "{habito.nome}": é o item {habito.id}. Não criei outro.'
                )
        return self._repo.criar_habito(limpar(nome), virada or time(0))

    def pendentes(self, agora: datetime) -> Lista:
        """O que falta hoje: hábitos não feitos e tarefas com data até hoje."""
        hoje = data_local(agora)
        tudo = self.todas(agora)
        return Lista(
            [situacao for situacao in tudo.habitos if not situacao.feito],
            [tarefa for tarefa in tudo.tarefas if tarefa.data and tarefa.data <= hoje],
        )

    def todas(self, agora: datetime) -> Lista:
        """Todos os hábitos e todas as tarefas abertas; as sem data ficam no fim."""
        tarefas = self._repo.listar_tarefas_abertas()
        tarefas.sort(key=lambda tarefa: (tarefa.data or date.max, tarefa.id))
        habitos = [self._situacao(habito, agora) for habito in self._repo.listar_habitos()]
        return Lista(habitos, tarefas)

    def concluir(
        self, item_id: int, agora: datetime, dia: date | None = None
    ) -> SituacaoHabito | Tarefa:
        """Conclui o item. Com "dia", o hábito só é marcado se ainda for aquele dia."""
        item = self._buscar(item_id)
        if isinstance(item, Habito):
            if dia is not None and dia != dia_do_habito(agora, item.virada):
                raise ErroRotina(
                    f'Esse botão de "{item.nome}" é de outro dia. '
                    f"Para marcar agora, use /concluir {item.id}."
                )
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
            return self.alterar(item_id, nome=nome, virada=virada)
        if limpar(texto).lower() == "sem data":
            return self.alterar(item_id, sem_data=True)
        nome, data = extrair_data(texto, data_local(agora))
        return self.alterar(item_id, nome=nome, data=data)

    def alterar(
        self,
        item_id: int,
        nome: str = "",
        data: date | None = None,
        virada: time | None = None,
        sem_data: bool = False,
    ) -> Item:
        """Muda só os campos informados."""
        item = self._buscar(item_id)
        nome = limpar(nome) or item.nome
        if isinstance(item, Habito):
            if data or sem_data:
                raise ErroRotina(f'"{item.nome}" é um hábito e não tem data.')
            return self._salvar(
                replace(item, nome=nome, virada=item.virada if virada is None else virada)
            )
        if virada is not None:
            raise ErroRotina(f'"{item.nome}" é uma tarefa e não tem horário de virada.')
        return self._salvar(
            replace(item, nome=nome, data=None if sem_data else data or item.data)
        )

    def virar_tarefa(self, item_id: int, agora: datetime, data: date | None = None) -> Tarefa:
        """Transforma o hábito em tarefa, com o mesmo número. Sem data, fica para hoje."""
        habito = self._buscar(item_id)
        if isinstance(habito, Tarefa):
            raise ErroRotina(f'"{habito.nome}" já é uma tarefa.')
        dia = dia_do_habito(agora, habito.virada)
        conclusoes = self._repo.conclusoes(habito.id)
        if conclusoes - {dia}:
            raise ErroRotina(
                f'"{habito.nome}" já tem dias anteriores marcados, que seriam perdidos. '
                f"Se quiser mesmo, use /apagar {habito.id} e crie uma tarefa."
            )
        tarefa = Tarefa(
            habito.id, habito.nome, data or data_local(agora), agora if conclusoes else None
        )
        self._salvar(tarefa)
        self._repo.desmarcar(habito.id, dia)
        return tarefa

    def virar_habito(self, item_id: int, agora: datetime) -> Habito:
        """Transforma a tarefa em hábito, com o mesmo número."""
        tarefa = self._buscar(item_id)
        if isinstance(tarefa, Habito):
            raise ErroRotina(f'"{tarefa.nome}" já é um hábito.')
        habito = self._salvar(Habito(tarefa.id, tarefa.nome))
        if tarefa.concluida_em and data_local(tarefa.concluida_em) == data_local(agora):
            self._repo.marcar(habito.id, data_local(agora))
        return habito

    def juntar(self, item_id: int, outro_id: int, agora: datetime) -> SituacaoHabito:
        """Faz dois hábitos dividirem a sequência: fazer um dos dois já mantém o dia."""
        if item_id == outro_id:
            raise ErroRotina("Diga dois hábitos diferentes. Ex.: /juntar 2 3")
        habito, outro = self._buscar_habito(item_id), self._buscar_habito(outro_id)
        grupo = habito.grupo or habito.id
        juntos = [habito, outro]
        if outro.grupo and outro.grupo != grupo:
            juntos += [h for h in self._repo.listar_habitos() if h.grupo == outro.grupo]
        for item in juntos:
            self._salvar(replace(item, grupo=grupo))
        return self._situacao(self._buscar_habito(item_id), agora)

    def separar(self, item_id: int, agora: datetime) -> SituacaoHabito:
        """O hábito volta a contar só os próprios dias."""
        habito = self._salvar(replace(self._buscar_habito(item_id), grupo=None))
        return self._situacao(habito, agora)

    def buscar(self, item_id: int) -> Item:
        return self._buscar(item_id)

    def apagar(self, item_id: int) -> Item:
        item = self._buscar(item_id)
        self._repo.apagar(item_id)
        return item

    def _buscar(self, item_id: int) -> Item:
        item = self._repo.buscar(item_id)
        if item is None:
            raise ErroRotina(f"Não achei o item {item_id}. Veja os números em /todas.")
        return item

    def _buscar_habito(self, item_id: int) -> Habito:
        item = self._buscar(item_id)
        if not isinstance(item, Habito):
            raise ErroRotina(f'"{item.nome}" é uma tarefa. Só hábitos têm sequência.')
        return item

    def _salvar(self, item: Item) -> Item:
        self._repo.salvar(item)
        return item

    def _situacao(self, habito: Habito, agora: datetime) -> SituacaoHabito:
        dia = dia_do_habito(agora, habito.virada)
        conclusoes = self._repo.conclusoes(habito.id)
        return SituacaoHabito(
            habito,
            dia,
            dia in conclusoes,
            calcular_sequencia(conclusoes | self._conclusoes_do_grupo(habito), dia),
        )

    def _conclusoes_do_grupo(self, habito: Habito) -> set[date]:
        if habito.grupo is None:
            return set()
        outros = [
            h for h in self._repo.listar_habitos()
            if h.grupo == habito.grupo and h.id != habito.id
        ]
        return set().union(*(self._repo.conclusoes(h.id) for h in outros))
