"""Recebe um texto e devolve um texto. Serve ao terminal e ao Telegram."""

from collections.abc import Callable
from datetime import date, datetime

from rotina.datas import DIAS_DA_SEMANA, data_local
from rotina.modelos import ErroRotina, Habito, Item, Tarefa
from rotina.servico import Lista, Rotina, SituacaoHabito

Interprete = Callable[[str, Rotina, datetime], str]

AJUDA = """\
Escreva qualquer texto para criar uma tarefa. Ex.: pagar boleto sexta

/hoje - o que falta hoje: hábitos não feitos, tarefas de hoje e atrasadas
/todas - todos os hábitos e tarefas abertas, inclusive futuras e sem data
/tarefa TEXTO - cria uma tarefa
/habito NOME [HORA] - cria um hábito. Ex.: /habito AWS Builder Center 21h
/concluir N - conclui o item N
/desfazer N - desfaz a conclusão do item N
/editar N TEXTO - muda o nome, a data ou a virada. Ex.: /editar 3 amanhã
/editar N sem data - tira a data da tarefa
/juntar N N - dois hábitos passam a dividir a mesma sequência
/separar N - o hábito volta a ter sequência própria
/apagar N - apaga o item N de vez
/ajuda - mostra esta ajuda"""


AJUDA_IA = (
    "Escreva do seu jeito. Ex.: já fiz o duolingo; pagar a luz sexta\n\n"
    + AJUDA.split("\n\n", 1)[1]
)


def responder(
    texto: str, rotina: Rotina, agora: datetime, interpretar: Interprete | None = None
) -> str:
    """Responde a uma mensagem. Sem "interpretar", todo texto livre vira tarefa."""
    ajuda = AJUDA_IA if interpretar else AJUDA
    texto = texto.strip()
    if not texto:
        return ajuda
    try:
        if texto.startswith("/"):
            return _executar(texto, rotina, agora, ajuda)
        if interpretar:
            return interpretar(texto, rotina, agora)
        return "Tarefa criada: " + descrever(rotina.criar_tarefa(texto, agora))
    except ErroRotina as erro:
        return str(erro)


def _executar(texto: str, rotina: Rotina, agora: datetime, ajuda: str) -> str:
    comando, *partes = texto.split(maxsplit=1)
    resto = partes[0] if partes else ""
    # Em alguns casos o Telegram manda "/hoje@nome_do_bot".
    match comando.lower().partition("@")[0]:
        case "/hoje":
            return _mostrar_hoje(rotina.pendentes(agora), data_local(agora))
        case "/todas":
            return _mostrar_todas(rotina.todas(agora), data_local(agora))
        case "/tarefa":
            return "Tarefa criada: " + descrever(rotina.criar_tarefa(resto, agora))
        case "/habito":
            return "Hábito criado: " + descrever(rotina.criar_habito(resto))
        case "/concluir":
            return mostrar_conclusao(rotina.concluir(_ler_numero(resto), agora))
        case "/desfazer":
            return mostrar_desfeito(rotina.desfazer(_ler_numero(resto), agora))
        case "/editar":
            numero, _, novo_texto = resto.partition(" ")
            return "Editado: " + descrever(
                rotina.editar(_ler_numero(numero), novo_texto, agora)
            )
        case "/juntar":
            numero, _, outro = resto.partition(" ")
            situacao = rotina.juntar(_ler_numero(numero), _ler_numero(outro.strip()), agora)
            return f"Agora dividem a sequência: {_dias(situacao.sequencia)}."
        case "/separar":
            situacao = rotina.separar(_ler_numero(resto), agora)
            return f"Sequência própria: {_dias(situacao.sequencia)}."
        case "/apagar":
            return "Apagado: " + descrever(rotina.apagar(_ler_numero(resto)))
        case "/ajuda" | "/start":
            return ajuda
        case _:
            return f"Não conheço o comando {comando}. Veja /ajuda."


def _ler_numero(texto: str) -> int:
    # O limite de tamanho evita números que não cabem no banco.
    if not (texto.isdecimal() and len(texto) <= 9):
        raise ErroRotina("Diga o número do item. Ex.: /concluir 3")
    return int(texto)


def _mostrar_hoje(lista: Lista, hoje: date) -> str:
    if not lista.habitos and not lista.tarefas:
        return f"Hoje, {dia_curto(hoje)}: nada pendente."
    return mostrar_lista(f"Hoje, {dia_curto(hoje)}", lista, hoje)


def mostrar_dia(rotina: Rotina, dia: date, agora: datetime) -> str:
    """O que está previsto para um dia: todos os hábitos e as tarefas com aquela data."""
    hoje = data_local(agora)
    if dia == hoje:
        return _mostrar_hoje(rotina.pendentes(agora), hoje)
    if dia < hoje:
        raise ErroRotina("Só consigo listar de hoje em diante.")
    tudo = rotina.todas(agora)
    # A sequência fica de fora: até lá ela ainda pode mudar.
    habitos = [f"[{s.habito.id}] {s.habito.nome}" for s in tudo.habitos]
    tarefas = [f"[{t.id}] {t.nome}" for t in tudo.tarefas if t.data == dia]
    titulo = dia_curto(dia).capitalize()
    if not habitos and not tarefas:
        return f"{titulo}: nada previsto."
    linhas = [titulo]
    if habitos:
        linhas += ["", "Hábitos", *habitos]
    linhas += ["", "Tarefas", *(tarefas or ["nenhuma"])]
    return "\n".join(linhas)


def _mostrar_todas(lista: Lista, hoje: date) -> str:
    if not lista.habitos and not lista.tarefas:
        return "Nenhum hábito nem tarefa aberta."
    return mostrar_lista("Tudo", lista, hoje)


def mostrar_lista(titulo: str, lista: Lista, hoje: date) -> str:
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
    if situacao.dia > hoje:
        detalhes.append(f"já conta para {dia_curto(situacao.dia)}")
    elif situacao.dia < hoje:
        detalhes.append(f"ainda conta para {dia_curto(situacao.dia)}")
    feito = " ✅" if situacao.feito else ""
    return f"[{situacao.habito.id}] {situacao.habito.nome} ({', '.join(detalhes)}){feito}"


def _linha_tarefa(tarefa: Tarefa, hoje: date) -> str:
    linha = f"[{tarefa.id}] {tarefa.nome}"
    if tarefa.data is None:
        return linha
    if tarefa.data < hoje:
        return f"{linha} (atrasada, era {dia_curto(tarefa.data)})"
    return f"{linha} ({'hoje' if tarefa.data == hoje else dia_curto(tarefa.data)})"


def mostrar_conclusao(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return f"✅ [{resultado.id}] {resultado.nome}"
    return (
        f"✅ [{resultado.habito.id}] {resultado.habito.nome}, contando para "
        f"{dia_curto(resultado.dia)}. Sequência: {_dias(resultado.sequencia)}."
    )


def mostrar_desfeito(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return "Tarefa reaberta: " + descrever(resultado)
    return (
        f"Desmarcado: [{resultado.habito.id}] {resultado.habito.nome}, em "
        f"{dia_curto(resultado.dia)}. Sequência: {_dias(resultado.sequencia)}."
    )


def descrever(item: Item) -> str:
    if isinstance(item, Habito):
        return f"[{item.id}] {item.nome} (vira às {item.virada:%H:%M})"
    return f"[{item.id}] {item.nome} ({dia_curto(item.data) if item.data else 'sem data'})"


def dia_curto(data: date) -> str:
    return f"{DIAS_DA_SEMANA[data.weekday()]}, {data:%d/%m}"


def _dias(total: int) -> str:
    return f"{total} dia" if total == 1 else f"{total} dias"
