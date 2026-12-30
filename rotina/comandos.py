"""Recebe um texto e devolve uma resposta. Serve ao terminal e ao Telegram."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from itertools import groupby

from rotina.datas import DIAS_DA_SEMANA, data_local
from rotina.formato import negrito
from rotina.modelos import ErroRotina, Habito, Item, Tarefa
from rotina.servico import Lista, Rotina, SituacaoHabito


@dataclass(frozen=True)
class Resposta:
    texto: str
    # Itens da resposta que dá para concluir com um toque, onde houver botões.
    lista: Lista | None = None
    # Itens que só serão apagados se a pessoa confirmar.
    apagar: tuple[Item, ...] = ()


Interprete = Callable[[str, Rotina, datetime], Resposta]

_COMANDOS = f"""\
📋 {negrito("Ver")}
/hoje - o que falta hoje, com as atrasadas
/semdata - só as tarefas sem data
/todas - hábitos, tarefas de cada dia e sem data

➕ {negrito("Criar")}
/tarefa TEXTO - ex.: /tarefa pagar boleto sexta
/habito NOME [HORA] - ex.: /habito AWS Builder Center 21h
/habito NOME com sequência - conta os dias seguidos 🔥

✅ {negrito("Concluir")}
/concluir N - conclui o item N
/desfazer N - desfaz a conclusão

✏️ {negrito("Mudar")}
/editar N TEXTO - muda nome, data ou virada. Ex.: /editar 3 amanhã
/editar N sem data - tira a data da tarefa
/editar N com sequência - passa a contar os dias (ou sem sequência)
/sequencia N DIAS - corrige o total de dias seguidos
/juntar N N - dois hábitos dividem a mesma sequência
/separar N - o hábito volta a ter sequência própria
/apagar N - apaga o item de vez

/ajuda - mostra esta ajuda"""

AJUDA = f"""\
Escreva qualquer texto para criar uma tarefa. Ex.: pagar boleto sexta

{_COMANDOS}"""

AJUDA_IA = f"""\
💬 {negrito("Escreva do seu jeito")}
já fiz o duolingo
me lembra de pagar a luz sexta
o que tenho amanhã?

{_COMANDOS}"""


def responder(
    texto: str, rotina: Rotina, agora: datetime, interpretar: Interprete | None = None
) -> Resposta:
    """Responde a uma mensagem. Sem "interpretar", todo texto livre vira tarefa."""
    ajuda = AJUDA_IA if interpretar else AJUDA
    texto = texto.strip()
    if not texto:
        return Resposta(ajuda)
    try:
        if texto.startswith("/"):
            return como_resposta(_executar(texto, rotina, agora, ajuda))
        if interpretar:
            return interpretar(texto, rotina, agora)
        return Resposta(confirmar("➕ Tarefa criada", rotina.criar_tarefa(texto, agora)))
    except ErroRotina as erro:
        return Resposta(str(erro))


def como_resposta(resultado: str | Resposta) -> Resposta:
    return resultado if isinstance(resultado, Resposta) else Resposta(resultado)


def _executar(texto: str, rotina: Rotina, agora: datetime, ajuda: str) -> str | Resposta:
    comando, *partes = texto.split(maxsplit=1)
    resto = partes[0] if partes else ""
    # Em alguns casos o Telegram manda "/hoje@nome_do_bot".
    match comando.lower().partition("@")[0]:
        case "/hoje":
            return _mostrar_hoje(rotina.pendentes(agora), data_local(agora))
        case "/todas":
            return _mostrar_todas(rotina.todas(agora), data_local(agora))
        case "/semdata":
            return mostrar_sem_data(rotina, agora)
        case "/tarefa":
            return confirmar("➕ Tarefa criada", rotina.criar_tarefa(resto, agora))
        case "/habito":
            return confirmar("➕ Hábito criado", rotina.criar_habito(resto))
        case "/concluir":
            return mostrar_conclusao(rotina.concluir(_ler_numero(resto), agora))
        case "/desfazer":
            return mostrar_desfeito(rotina.desfazer(_ler_numero(resto), agora))
        case "/editar":
            numero, _, novo_texto = resto.partition(" ")
            return confirmar(
                "✏️ Editado", rotina.editar(_ler_numero(numero), novo_texto, agora)
            )
        case "/sequencia":
            numero, _, dias = resto.partition(" ")
            if not dias.strip().isdecimal() or len(dias.strip()) > 9:
                raise ErroRotina("Diga o número do item e os dias. Ex.: /sequencia 3 10")
            situacao = rotina.definir_sequencia(_ler_numero(numero), int(dias), agora)
            return mostrar_sequencia(situacao)
        case "/juntar":
            numero, _, outro = resto.partition(" ")
            situacao = rotina.juntar(_ler_numero(numero), _ler_numero(outro.strip()), agora)
            return f"🔗 {negrito('Agora dividem a sequência')}\n🔥 {_dias(situacao.sequencia)}"
        case "/separar":
            situacao = rotina.separar(_ler_numero(resto), agora)
            return f"✂️ {negrito('Sequência própria')}\n🔥 {_dias(situacao.sequencia)}"
        case "/apagar":
            return confirmar("🗑️ Apagado", rotina.apagar(_ler_numero(resto)))
        case "/ajuda" | "/start":
            return ajuda
        case _:
            return f"Não conheço o comando {comando}. Veja /ajuda."


def _ler_numero(texto: str) -> int:
    # O limite de tamanho evita números que não cabem no banco.
    if not (texto.isdecimal() and len(texto) <= 9):
        raise ErroRotina("Diga o número do item. Ex.: /concluir 3")
    return int(texto)


def _mostrar_hoje(lista: Lista, hoje: date) -> Resposta:
    if not lista.habitos and not lista.tarefas:
        return Resposta(f"🎉 {negrito(f'Hoje · {dia_curto(hoje)}')}\nNada pendente.")
    return Resposta(mostrar_lista(f"📅 Hoje · {dia_curto(hoje)}", lista, hoje), lista)


def _mostrar_todas(lista: Lista, hoje: date) -> str:
    if not lista.habitos and not lista.tarefas:
        return "Nenhum hábito nem tarefa aberta."
    secoes = [("🔁 Hábitos", [_linha_habito(situacao, hoje) for situacao in lista.habitos])]
    atrasadas = [t for t in lista.tarefas if t.data and t.data < hoje]
    secoes.append(
        ("⚠️ Atrasadas", [f"{t.id}. {t.nome} · era {dia_curto(t.data)}" for t in atrasadas])
    )
    # As tarefas já chegam em ordem de data, como o groupby precisa.
    seguintes = [t for t in lista.tarefas if t.data and t.data >= hoje]
    for dia, tarefas in groupby(seguintes, key=lambda tarefa: tarefa.data):
        nome = f"Hoje · {dia_curto(dia)}" if dia == hoje else dia_curto(dia).capitalize()
        secoes.append((f"📅 {nome}", [f"{t.id}. {t.nome}" for t in tarefas]))
    secoes.append(("📝 Sem data", [f"{t.id}. {t.nome}" for t in lista.tarefas if not t.data]))
    return _montar("🗂️ Tudo", secoes)


def mostrar_sem_data(rotina: Rotina, agora: datetime) -> Resposta:
    tarefas = [tarefa for tarefa in rotina.todas(agora).tarefas if tarefa.data is None]
    if not tarefas:
        return Resposta("Nenhuma tarefa sem data.")
    linhas = "\n".join(f"{t.id}. {t.nome}" for t in tarefas)
    return Resposta(f"{negrito('📝 Sem data')}\n{linhas}", Lista([], tarefas))


def mostrar_dia(rotina: Rotina, dia: date, agora: datetime) -> Resposta:
    """O que está previsto para um dia: todos os hábitos e as tarefas com aquela data."""
    hoje = data_local(agora)
    if dia == hoje:
        return _mostrar_hoje(rotina.pendentes(agora), hoje)
    if dia < hoje:
        raise ErroRotina("Só consigo listar de hoje em diante.")
    tudo = rotina.todas(agora)
    # A sequência fica de fora: até lá ela ainda pode mudar.
    habitos = [
        f"{s.habito.id}. {s.habito.nome}" + (" ✅" if s.feito and s.dia == dia else "")
        for s in tudo.habitos
    ]
    tarefas = [f"{t.id}. {t.nome}" for t in tudo.tarefas if t.data == dia]
    titulo = f"📅 {dia_curto(dia).capitalize()}"
    return Resposta(_montar(titulo, [("🔁 Hábitos", habitos), ("📌 Tarefas", tarefas or ["nenhuma"])]))


def mostrar_lista(titulo: str, lista: Lista, hoje: date) -> str:
    return _montar(
        titulo,
        [
            ("🔁 Hábitos", [_linha_habito(situacao, hoje) for situacao in lista.habitos]),
            ("📌 Tarefas", [_linha_tarefa(tarefa, hoje) for tarefa in lista.tarefas]),
        ],
    )


def _montar(titulo: str, secoes: list[tuple[str, list[str]]]) -> str:
    """Junta as seções. As vazias ficam de fora."""
    linhas = [negrito(titulo)]
    for nome, itens in secoes:
        if itens:
            linhas += ["", negrito(nome), *itens]
    return "\n".join(linhas)


def _linha_habito(situacao: SituacaoHabito, hoje: date) -> str:
    partes = [f"{situacao.habito.id}. {situacao.habito.nome}"]
    if situacao.sequencia:
        partes.append(f"🔥 {_dias(situacao.sequencia)}")
    if situacao.dia > hoje:
        partes.append(f"já conta para {dia_curto(situacao.dia)}")
    elif situacao.dia < hoje:
        partes.append(f"ainda conta para {dia_curto(situacao.dia)}")
    return " · ".join(partes) + (" ✅" if situacao.feito else "")


def _linha_tarefa(tarefa: Tarefa, hoje: date) -> str:
    linha = f"{tarefa.id}. {tarefa.nome}"
    if tarefa.data is None:
        return linha
    if tarefa.data < hoje:
        return f"{linha} · ⚠️ atrasada, era {dia_curto(tarefa.data)}"
    return f"{linha} · {'hoje' if tarefa.data == hoje else dia_curto(tarefa.data)}"


def mostrar_conclusao(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return f"✅ {negrito(f'{resultado.id}. {resultado.nome}')}"
    vale = f"vale para {dia_curto(resultado.dia)}"
    if resultado.sequencia is not None:
        vale = f"🔥 {_dias(resultado.sequencia)} · {vale}"
    return f"✅ {negrito(f'{resultado.habito.id}. {resultado.habito.nome}')}\n{vale}"


def mostrar_sequencia(situacao: SituacaoHabito) -> str:
    return (
        f"{negrito('🔥 Sequência corrigida')}\n"
        f"{situacao.habito.id}. {situacao.habito.nome} · {_dias(situacao.sequencia)}"
    )


def mostrar_desfeito(resultado: SituacaoHabito | Tarefa) -> str:
    if isinstance(resultado, Tarefa):
        return confirmar("↩️ Tarefa reaberta", resultado)
    linha = f"{resultado.habito.id}. {resultado.habito.nome} · {dia_curto(resultado.dia)}"
    if resultado.sequencia is not None:
        linha += f" · 🔥 {_dias(resultado.sequencia)}"
    return f"{negrito('↩️ Desmarcado')}\n{linha}"


def confirmar(titulo: str, item: Item) -> str:
    if isinstance(item, Habito):
        detalhe = f"vira às {item.virada:%H:%M}"
        if item.conta_sequencia:
            detalhe += " · 🔥 conta sequência"
    else:
        detalhe = dia_curto(item.data) if item.data else "sem data"
    return f"{negrito(titulo)}\n{item.id}. {item.nome} · {detalhe}"


def dia_curto(data: date) -> str:
    return f"{DIAS_DA_SEMANA[data.weekday()]}, {data:%d/%m}"


def _dias(total: int) -> str:
    return f"{total} dia" if total == 1 else f"{total} dias"
