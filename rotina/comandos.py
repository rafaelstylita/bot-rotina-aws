"""Recebe um texto e devolve um texto. Serve ao terminal e, depois, ao Telegram."""

from datetime import date, datetime

from rotina.datas import DIAS_DA_SEMANA, data_local
from rotina.modelos import ErroRotina, Habito, Item, Tarefa
from rotina.servico import Lista, Rotina, SituacaoHabito

AJUDA = """\
Escreva qualquer texto para criar uma tarefa. Ex.: pagar boleto sexta

/hoje - o que falta hoje: hábitos não feitos, tarefas de hoje e atrasadas
/todas - todos os hábitos e tarefas abertas, inclusive futuras e sem data
/habito NOME [HORA] - cria um hábito. Ex.: /habito AWS Builder Center 21h
/concluir N - conclui o item N
/desfazer N - desfaz a conclusão do item N
/editar N TEXTO - muda o nome, a data ou a virada. Ex.: /editar 3 amanhã
/editar N sem data - tira a data da tarefa
/apagar N - apaga o item N de vez
/ajuda - mostra esta ajuda"""


def responder(texto: str, rotina: Rotina, agora: datetime) -> str:
    texto = texto.strip()
    if not texto:
        return AJUDA
    try:
        if texto.startswith("/"):
            return _executar(texto, rotina, agora)
        return "Tarefa criada: " + _descrever(rotina.criar_tarefa(texto, agora))
    except ErroRotina as erro:
        return str(erro)


def _executar(texto: str, rotina: Rotina, agora: datetime) -> str:
    comando, *partes = texto.split(maxsplit=1)
    resto = partes[0] if partes else ""
    match comando.lower():
        case "/hoje":
            return _mostrar_hoje(rotina.pendentes(agora), data_local(agora))
        case "/todas":
            return _mostrar_todas(rotina.todas(agora), data_local(agora))
        case "/habito":
            return "Hábito criado: " + _descrever(rotina.criar_habito(resto))
        case "/concluir":
            return _mostrar_conclusao(rotina.concluir(_ler_numero(resto), agora))
        case "/desfazer":
            return _mostrar_desfeito(rotina.desfazer(_ler_numero(resto), agora))
        case "/editar":
            numero, _, novo_texto = resto.partition(" ")
            return "Editado: " + _descrever(
                rotina.editar(_ler_numero(numero), novo_texto, agora)
            )
        case "/apagar":
            return "Apagado: " + _descrever(rotina.apagar(_ler_numero(resto)))
        case "/ajuda":
            return AJUDA
        case _:
            return f"Não conheço o comando {comando}. Veja /ajuda."


def _ler_numero(texto: str) -> int:
    # O limite de tamanho evita números que não cabem no banco.
    if not (texto.isdecimal() and len(texto) <= 9):
        raise ErroRotina("Diga o número do item. Ex.: /concluir 3")
    return int(texto)


def _mostrar_hoje(lista: Lista, hoje: date) -> str:
    if not lista.habitos and not lista.tarefas:
        return f"Hoje, {_dia(hoje)}: nada pendente."
    return _montar(f"Hoje, {_dia(hoje)}", lista, hoje)


def _mostrar_todas(lista: Lista, hoje: date) -> str:
    if not lista.habitos and not lista.tarefas:
        return "Nenhum hábito nem tarefa aberta."
    return _montar("Tudo", lista, hoje)


def _montar(titulo: str, lista: Lista, hoje: date) -> str:
    linhas = [titulo]
    if lista.habitos:
        linhas += ["", "Hábitos"]
        linhas += [_linha_habito(situacao, hoje) for situacao in lista.habitos]
    if lista.tarefas:
        linhas += ["", "Tarefas"]
        linhas += [_linha_tarefa(tarefa, hoje) for tarefa in lista.tarefas]
    return "\n".join(linhas)


def _linha_habito(situacao: SituacaoHabito, hoje: date) -> str:
    detalhes = [f"sequência: {_dias(situacao.sequencia)}"]
    if situacao.feito:
        detalhes.append("feito")
    if situacao.dia > hoje:
        detalhes.append(f"já conta para {_dia(situacao.dia)}")
    elif situacao.dia < hoje:
        detalhes.append(f"ainda conta para {_dia(situacao.dia)}")
    return f"[{situacao.habito.id}] {situacao.habito.nome} ({', '.join(detalhes)})"


def _linha_tarefa(tarefa: Tarefa, hoje: date) -> str:
    linha = f"[{tarefa.id}] {tarefa.nome}"
    if tarefa.data is None:
        return linha
    if tarefa.data < hoje:
        return f"{linha} (atrasada, era {_dia(tarefa.data)})"
    return f"{linha} ({'hoje' if tarefa.data == hoje else _dia(tarefa.data)})"


def _mostrar_conclusao(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return f"Concluída: [{resultado.id}] {resultado.nome}"
    return (
        f"Feito: [{resultado.habito.id}] {resultado.habito.nome}, contando para "
        f"{_dia(resultado.dia)}. Sequência: {_dias(resultado.sequencia)}."
    )


def _mostrar_desfeito(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return "Tarefa reaberta: " + _descrever(resultado)
    return (
        f"Desmarcado: [{resultado.habito.id}] {resultado.habito.nome}, em "
        f"{_dia(resultado.dia)}. Sequência: {_dias(resultado.sequencia)}."
    )


def _descrever(item: Item) -> str:
    if isinstance(item, Habito):
        return f"[{item.id}] {item.nome} (vira às {item.virada:%H:%M})"
    return f"[{item.id}] {item.nome} ({_dia(item.data) if item.data else 'sem data'})"


def _dia(data: date) -> str:
    return f"{DIAS_DA_SEMANA[data.weekday()]}, {data:%d/%m}"


def _dias(total: int) -> str:
    return f"{total} dia" if total == 1 else f"{total} dias"
