from datetime import date, time

import pytest
from botocore.exceptions import EndpointConnectionError

from rotina.ia import InterpreteBedrock
from rotina.formato import sem_formato
from tests.apoio import em


class BedrockFalso:
    def __init__(self, *acoes, parada="tool_use", erro=None):
        self.acoes, self.parada, self.erro, self.pedidos = acoes, parada, erro, []

    def converse(self, **pedido):
        self.pedidos.append(pedido)
        if self.erro:
            raise self.erro
        blocos = [{"toolUse": {"toolUseId": "x", "name": n, "input": d}} for n, d in self.acoes]
        return {
            "stopReason": self.parada,
            "output": {"message": {"role": "assistant", "content": [{"text": "ok"}, *blocos]}},
        }


@pytest.fixture
def pedir(rotina):
    def _pedir(*acoes, texto="oi", **opcoes):
        cliente = BedrockFalso(*acoes, **opcoes)
        resposta = InterpreteBedrock(cliente, "modelo")(texto, rotina, em(28))
        return sem_formato(resposta.texto), cliente

    return _pedir


def test_executa_varias_acoes(pedir, rotina, repo):
    rotina.criar_habito("Duolingo")
    resposta, _ = pedir(
        ("concluir", {"numero": 1}),
        ("criar_tarefa", {"nome": "pagar luz", "data": "2027-01-15"}),
        ("criar_habito", {"nome": "Ler", "virada": "21:00"}),
        texto="já fiz o duolingo, pagar luz dia 15 e criar o hábito ler às 21h",
    )
    assert "✅ 1. Duolingo" in resposta
    assert "➕ Tarefa criada\n2. pagar luz · sexta, 15/01" in resposta
    assert repo.buscar(2).data == date(2027, 1, 15)
    assert repo.buscar(3).virada == time(21)


def test_edita_desfaz_e_lista(pedir, rotina, repo):
    tarefa = rotina.criar_tarefa("boleto amanhã", em(28))
    pedir(("editar", {"numero": 1, "nome": "boleto da luz"}))
    assert (repo.buscar(1).nome, repo.buscar(1).data) == ("boleto da luz", tarefa.data)
    pedir(("editar", {"numero": 1, "sem_data": True}))
    assert repo.buscar(1).data is None
    rotina.concluir(1, em(28))
    assert "Tarefa reaberta" in pedir(("desfazer", {"numero": 1}))[0]
    assert "Nada pendente" in pedir(("listar_dia", {"data": "2026-12-28"}))[0]
    assert "boleto da luz" in pedir(("listar_tudo", {}))[0]


@pytest.mark.parametrize(
    "acao, trecho",
    [
        (("apagar", {"numero": 1}), "/apagar 1"),
        (("concluir", {"numero": 99}), "Não achei o item 99"),
        (("concluir", {"numero": "abc"}), "Não entendi"),
        (("concluir", {"numero": 10**12}), "Não entendi"),
        (("concluir", {}), "Não entendi"),
        (("criar_tarefa", {"nome": "x", "data": "sexta"}), "Não entendi"),
        (("criar_tarefa", {"nome": 5}), "Não entendi"),
        (("criar_tarefa", {"nome": "  "}), "Faltou"),
        (("editar", {"numero": 1, "virada": "21:00"}), "é uma tarefa"),
        (("formatar_disco", {}), "Não entendi"),
    ],
)
def test_dado_invalido_nao_muda_nada(pedir, rotina, repo, acao, trecho):
    tarefa = rotina.criar_tarefa("boleto", em(28))
    assert trecho in pedir(acao)[0]
    assert repo.listar_tarefas_abertas() == [tarefa]


def test_falha_resposta_cortada_e_texto_longo_nao_mudam_nada(pedir, repo):
    acao = ("criar_tarefa", {"nome": "x"})
    fora = EndpointConnectionError(endpoint_url="https://bedrock")
    assert "não mudei nada" in pedir(acao, erro=fora)[0]
    assert "Não entendi" in pedir(acao, parada="max_tokens")[0]
    assert "Não entendi" in pedir(parada="end_turn")[0]
    resposta, cliente = pedir(acao, texto="a" * 501)
    assert "longa demais" in resposta and not cliente.pedidos
    assert repo.listar_tarefas_abertas() == []


def test_modelo_recebe_datas_e_itens(pedir, rotina):
    rotina.criar_habito("Duolingo")
    rotina.criar_tarefa("boleto sexta", em(28))
    sistema = pedir(parada="end_turn")[1].pedidos[0]["system"][0]["text"]
    assert "2026-12-29 terça, 29/12 amanhã" in sistema
    assert "1. hábito: Duolingo (não feito)" in sistema
    assert "2. tarefa: boleto (2027-01-01)" in sistema


def test_lista_o_dia_pedido(pedir, rotina):
    rotina.criar_habito("Duolingo")
    rotina.concluir(1, em(28))
    for texto in ("de hoje hoje", "de amanhã amanhã", "sem data"):
        rotina.criar_tarefa(texto, em(28))
    assert pedir(("listar_dia", {"data": "2026-12-29"}))[0] == (
        "📅 Terça, 29/12\n\n🔁 Hábitos\n1. Duolingo\n\n📌 Tarefas\n3. de amanhã"
    )
    assert "Tarefas\nnenhuma" in pedir(("listar_dia", {"data": "2026-12-30"}))[0]
    assert "de hoje em diante" in pedir(("listar_dia", {"data": "2026-12-27"}))[0]


def test_lista_de_hoje_leva_os_itens_para_os_botoes(rotina):
    rotina.criar_habito("Duolingo")
    rotina.criar_tarefa("boleto hoje", em(28))

    def listas(*acoes):
        return InterpreteBedrock(BedrockFalso(*acoes), "modelo")("oi", rotina, em(28)).lista

    hoje = ("listar_dia", {"data": "2026-12-28"})
    assert [t.nome for t in listas(hoje).tarefas] == ["boleto"]
    assert not listas(("concluir", {"numero": 1}), hoje).habitos
    assert listas(("listar_dia", {"data": "2026-12-29"})) is None
    assert listas(("listar_tudo", {})) is None


@pytest.mark.parametrize("texto", ["quero ler todo dia", "hábito novo: ler", "ler toda noite"])
def test_habito_so_e_criado_com_pista_no_texto(pedir, repo, texto):
    pedir(("criar_habito", {"nome": "ler"}), texto=texto)
    assert [h.nome for h in repo.listar_habitos()] == ["ler"]


def test_sem_pista_de_habito_vira_tarefa_com_a_data_do_texto(pedir, repo):
    acao = ("criar_habito", {"nome": "estudar inglês"})
    assert "Tarefa criada" in pedir(acao, texto="estudar ingles hoje")[0]
    assert repo.listar_habitos() == []
    assert repo.listar_tarefas_abertas()[0].data == date(2026, 12, 28)


def test_corrige_o_tipo_do_item(pedir, rotina):
    rotina.criar_habito("estudar inglês")
    assert "Agora é uma tarefa" in pedir(("virar_tarefa", {"numero": 1}))[0]
    assert "Agora é um hábito" in pedir(("virar_habito", {"numero": 1}))[0]


def test_troca_de_tipo_so_um_item_por_vez(pedir, rotina, repo):
    habitos = [rotina.criar_habito(nome) for nome in ("Espanhol", "Inglês")]
    resposta = pedir(("virar_tarefa", {"numero": 1}), ("virar_tarefa", {"numero": 2}))[0]
    assert "De qual item" in resposta
    assert repo.listar_habitos() == habitos


@pytest.mark.parametrize(
    "texto, tem_data",
    [("testar backup", False), ("testar backup hoje", True), ("backup dia 28", True)],
)
def test_nao_aceita_hoje_que_a_pessoa_nao_disse(pedir, repo, texto, tem_data):
    pedir(("criar_tarefa", {"nome": "testar backup", "data": "2026-12-28"}), texto=texto)
    assert (repo.listar_tarefas_abertas()[0].data is not None) == tem_data


def test_sequencia_so_com_a_palavra_no_texto(pedir, repo):
    acao = {"sequencia": True}
    pedir(("criar_habito", {"nome": "a", **acao}), texto="hábito a")
    pedir(("criar_habito", {"nome": "b"}), texto="hábito b com sequencia")
    pedir(("criar_habito", {"nome": "c", "sequencia": False}), texto="hábito c sem sequência")
    pedir(("editar", {"numero": 3, **acao}), texto="coloca sequência no c")
    assert [h.conta_sequencia for h in repo.listar_habitos()] == [False, True, True]


def test_lista_sem_data_e_nao_entendi(pedir, rotina):
    rotina.criar_tarefa("leite", em(28))
    rotina.criar_tarefa("boleto hoje", em(28))
    assert pedir(("listar_sem_data", {}))[0] == "📝 Sem data\n1. leite"
    assert "Não entendi" in pedir(("nao_entendi", {}))[0]


def test_afazer_parecido_nao_conclui_o_que_ja_existe(pedir, rotina, repo):
    rotina.criar_tarefa("backup do site", em(28))
    pedir(("concluir", {"numero": 1}), texto="testar backup")
    assert [t.nome for t in repo.listar_tarefas_abertas()] == [
        "backup do site", "testar backup",
    ]
    pedir(("concluir", {"numero": 1}), texto="concluir o backup do site")
    pedir(("concluir", {"numero": 2}), texto="fiz o teste do backup")
    assert repo.listar_tarefas_abertas() == []


def test_dia_seguinte_mostra_o_habito_ja_feito(rotina):
    rotina.criar_habito("AWS 21h")
    rotina.criar_habito("Duolingo")
    for numero in (1, 2):
        rotina.concluir(numero, em(28, 22))
    amanha, depois = (
        InterpreteBedrock(BedrockFalso(("listar_dia", {"data": dia})), "m")(
            "liste", rotina, em(28, 22)
        ).texto
        for dia in ("2026-12-29", "2026-12-30")
    )
    assert "1. AWS ✅\n2. Duolingo\n" in amanha
    assert "✅" not in depois


def test_numero_citado_vale_mais_que_a_escolha_da_ia(pedir, rotina, repo):
    rotina.criar_habito("AWS com sequência")
    rotina.criar_tarefa("pipeline amanhã", em(28))
    texto = "1 ja feito pro dia 29/12, marque e nao adicione na sequencia"
    assert "não mudei nada" in pedir(("concluir", {"numero": 2}), texto=texto)[0]
    assert len(repo.listar_tarefas_abertas()) == 1
    rotina.definir_sequencia(1, 3, em(28))
    assert "🔥 3 dias" in pedir(("concluir", {"numero": 1, "sem_somar": True}), texto=texto)[0]
    pedir(("editar", {"numero": 2, "data": "2026-12-31"}), texto="pipeline dia 1 às 21h, 1/1")
    assert repo.buscar(2).data == date(2026, 12, 31)


def test_ia_corrige_a_sequencia(pedir, rotina):
    rotina.criar_habito("Duolingo")
    acao = ("definir_sequencia", {"numero": 1, "dias": 5})
    assert "Duolingo · 5 dias" in pedir(acao, texto="a sequência do duolingo é 5")[0]
