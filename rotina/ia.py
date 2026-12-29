"""Entende texto livre com o Bedrock.

A IA só escolhe a ação e os dados. Quem valida, executa e escreve a resposta é o bot.
"""

import logging
import re
from datetime import date, datetime, time, timedelta

from botocore.exceptions import BotoCoreError, ClientError

from rotina.comandos import (
    Resposta,
    como_resposta,
    confirmar,
    dia_curto,
    mostrar_conclusao,
    mostrar_desfeito,
    mostrar_dia,
    responder,
)
from rotina.datas import data_local, extrair_data
from rotina.modelos import ErroRotina
from rotina.servico import Rotina

LIMITE_DO_TEXTO = 500
_LIMITE_DE_ACOES = 10

# Sem uma destas pistas, o que a pessoa pede é uma tarefa, mesmo que a IA ache que é hábito.
_PISTA_DE_HABITO = re.compile(
    r"h[áa]bito|todos? (os )?dias?|toda (manh[ãa]|tarde|noite)|cada dia|di[áa]ri|sempre",
    re.IGNORECASE,
)

_NAO_ENTENDI = "Não entendi. Para criar uma tarefa, use /tarefa TEXTO. Veja também /ajuda."
_FORA_DO_AR = (
    "Não consegui usar a IA agora e não mudei nada. "
    "Use os comandos: /tarefa TEXTO, /concluir N, /hoje. Veja /ajuda."
)

_INSTRUCOES = """\
Você interpreta mensagens em português para um bot pessoal de hábitos e tarefas.
Escolha a ferramenta certa para o pedido. Não converse e não invente itens.

- Hábito se repete todo dia. Tarefa é feita uma vez só.
- Só crie um hábito se a pessoa disser que é um hábito, ou algo de todo dia.
- "estudar inglês hoje" é uma tarefa com data de hoje, não um hábito.
- Para apagar, remover ou cancelar algo, use apagar; não liste. Se houver itens iguais
  e ela quiser apagar só um, escolha o de maior número.
- Se ela corrigir o tipo ("não é hábito, é tarefa"), use virar_tarefa ou virar_habito.
- Se ela corrigir algo sem dizer de qual item fala, é o item mais recente.
- Se a pessoa disser que já fez algo da lista, conclua o item. Não crie outro.
- Se ela mencionar vários itens, chame a ferramenta uma vez para cada um.
- Se não der para saber de qual item ela fala, não chame nenhuma ferramenta.
- Um afazer novo, como "comprar pão", é uma tarefa nova.
- Para listar sem um dia definido, use a data de hoje.
- Ao criar ou editar, só informe a data se a pessoa disser uma. Use o calendário abaixo.
- No nome da tarefa, não inclua a data nem expressões como "me lembra de".

{contexto}"""


def _ferramenta(nome: str, descricao: str, obrigatorios: list[str], /, **campos) -> dict:
    esquema = {"type": "object", "properties": campos, "required": obrigatorios}
    return {
        "toolSpec": {
            "name": nome,
            "description": descricao,
            "inputSchema": {"json": esquema},
        }
    }


_NUMERO = {"type": "integer", "description": "Número do item na lista"}
_NOME = {"type": "string", "description": "Nome curto do item"}
_DATA = {"type": "string", "description": "Data no formato AAAA-MM-DD"}
_VIRADA = {
    "type": "string",
    "description": "Hora em que o dia do hábito vira, HH:MM. Só se a pessoa disser.",
}
_FERRAMENTAS = [
    _ferramenta("criar_tarefa", "Cria uma tarefa", ["nome"], nome=_NOME, data=_DATA),
    _ferramenta("criar_habito", "Cria um hábito diário", ["nome"], nome=_NOME, virada=_VIRADA),
    _ferramenta("concluir", "Marca um item como feito", ["numero"], numero=_NUMERO),
    _ferramenta("desfazer", "Desfaz a conclusão de um item", ["numero"], numero=_NUMERO),
    _ferramenta(
        "editar", "Muda o nome, a data ou a virada de um item", ["numero"],
        numero=_NUMERO, nome=_NOME, data=_DATA, virada=_VIRADA,
        sem_data={"type": "boolean", "description": "true para tirar a data da tarefa"},
    ),
    _ferramenta(
        "virar_tarefa", "Corrige um hábito que na verdade é uma tarefa avulsa", ["numero"],
        numero=_NUMERO, data=_DATA,
    ),
    _ferramenta(
        "virar_habito", "Corrige uma tarefa que na verdade é um hábito", ["numero"],
        numero=_NUMERO,
    ),
    _ferramenta(
        "listar_dia", "Mostra os itens de um dia, como hoje, amanhã ou quarta", ["data"],
        data=_DATA,
    ),
    _ferramenta("listar_tudo", "Mostra todos os itens, de todos os dias", []),
    _ferramenta(
        "apagar", "Apaga, remove, exclui ou cancela um item da lista", ["numero"],
        numero=_NUMERO,
    ),
]


class InterpreteBedrock:
    def __init__(self, cliente, modelo: str):
        """Recebe o cliente boto3.client("bedrock-runtime") e o ID do modelo."""
        self._cliente = cliente
        self._modelo = modelo

    def __call__(self, texto: str, rotina: Rotina, agora: datetime) -> Resposta:
        if len(texto) > LIMITE_DO_TEXTO:
            return Resposta(
                f"Mensagem longa demais. Use até {LIMITE_DO_TEXTO} caracteres ou /tarefa."
            )
        try:
            resposta = self._cliente.converse(
                modelId=self._modelo,
                system=[{"text": _INSTRUCOES.format(contexto=_contexto(rotina, agora))}],
                messages=[{"role": "user", "content": [{"text": texto}]}],
                toolConfig={"tools": _FERRAMENTAS},
                inferenceConfig={"maxTokens": 800, "temperature": 0},
            )
        except (BotoCoreError, ClientError):
            logging.exception("Falha ao chamar o Bedrock")
            return Resposta(_FORA_DO_AR)
        # Uma resposta cortada ou barrada pode trazer ações incompletas.
        if resposta["stopReason"] != "tool_use":
            return Resposta(_NAO_ENTENDI)
        blocos = resposta["output"]["message"]["content"]
        acoes = [bloco["toolUse"] for bloco in blocos if "toolUse" in bloco]
        if not acoes or len(acoes) > _LIMITE_DE_ACOES:
            return Resposta(_NAO_ENTENDI)
        if sum(acao["name"] in ("virar_tarefa", "virar_habito") for acao in acoes) > 1:
            return Resposta("De qual item você fala? Diga o número. Ex.: o 3 é uma tarefa")
        respostas = [como_resposta(_tentar(acao, texto, rotina, agora)) for acao in acoes]
        listas = [resposta.lista for resposta in respostas if resposta.lista]
        return Resposta(
            "\n\n".join(resposta.texto for resposta in respostas),
            listas[-1] if listas else None,
            tuple(item for resposta in respostas for item in resposta.apagar),
        )


def _tentar(acao: dict, texto: str, rotina: Rotina, agora: datetime) -> str | Resposta:
    try:
        return _executar(acao["name"], acao["input"], texto, rotina, agora)
    except ErroRotina as erro:
        return str(erro)
    except (KeyError, TypeError, ValueError, AttributeError):
        logging.warning("A IA mandou dados inválidos para %s", acao.get("name"))
        return _NAO_ENTENDI


def _executar(
    nome: str, dados: dict, texto: str, rotina: Rotina, agora: datetime
) -> str | Resposta:
    match nome:
        case "criar_tarefa":
            tarefa = rotina.criar_tarefa_com_data(dados["nome"], _data(dados))
            return confirmar("➕ Tarefa criada", tarefa)
        case "criar_habito" if not _PISTA_DE_HABITO.search(texto):
            _, data = extrair_data(texto, data_local(agora))
            return confirmar("➕ Tarefa criada", rotina.criar_tarefa_com_data(dados["nome"], data))
        case "criar_habito":
            habito = rotina.criar_habito_com_virada(dados["nome"], _virada(dados))
            return confirmar("➕ Hábito criado", habito)
        case "concluir":
            return mostrar_conclusao(rotina.concluir(_numero(dados), agora))
        case "desfazer":
            return mostrar_desfeito(rotina.desfazer(_numero(dados), agora))
        case "editar":
            item = rotina.alterar(
                _numero(dados),
                nome=dados.get("nome") or "",
                data=_data(dados),
                virada=_virada(dados),
                sem_data=dados.get("sem_data") is True,
            )
            return confirmar("✏️ Editado", item)
        case "virar_tarefa":
            tarefa = rotina.virar_tarefa(_numero(dados), agora, _data(dados))
            return confirmar("🔄 Agora é uma tarefa", tarefa)
        case "virar_habito":
            return confirmar("🔄 Agora é um hábito", rotina.virar_habito(_numero(dados), agora))
        case "listar_dia":
            return mostrar_dia(rotina, _data(dados) or data_local(agora), agora)
        case "listar_tudo":
            return responder("/todas", rotina, agora)
        case "apagar":
            # A IA pode errar o item e apagar não tem volta: quem confirma é a pessoa.
            item = rotina.buscar(_numero(dados))
            return Resposta(
                confirmar("🗑️ Apagar este item?", item)
                + f"\n\nToque no botão para confirmar ou use /apagar {item.id}.",
                apagar=(item,),
            )
        case _:
            return _NAO_ENTENDI


def _numero(dados: dict) -> int:
    numero = int(dados["numero"])
    if not 0 < numero < 10**9:
        raise ValueError("Número fora do limite")
    return numero


def _data(dados: dict) -> date | None:
    return date.fromisoformat(dados["data"]) if dados.get("data") else None


def _virada(dados: dict) -> time | None:
    return time.fromisoformat(dados["virada"]) if dados.get("virada") else None


def _contexto(rotina: Rotina, agora: datetime) -> str:
    hoje = data_local(agora)
    # A lista pronta de dias evita que o modelo precise fazer conta com datas.
    dias = [hoje + timedelta(days=soma) for soma in range(8)]
    nomes = ["hoje", "amanhã", *[""] * 6]
    calendario = [
        f"{dia.isoformat()} {dia_curto(dia)} {nome}".strip()
        for dia, nome in zip(dias, nomes)
    ]
    tudo = rotina.todas(agora)
    itens = [
        f"{s.habito.id}. hábito: {s.habito.nome} ({'feito' if s.feito else 'não feito'})"
        for s in tudo.habitos
    ]
    itens += [f"{t.id}. tarefa: {t.nome} ({t.data or 'sem data'})" for t in tudo.tarefas]
    numeros = [s.habito.id for s in tudo.habitos] + [t.id for t in tudo.tarefas]
    recente = [f"Item mais recente: {max(numeros)}"] if numeros else []
    return "\n".join(
        ["Calendário:", *calendario, "", "Itens:", *(itens or ["nenhum"]), *recente]
    )
