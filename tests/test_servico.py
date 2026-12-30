from datetime import date, time

import pytest

from rotina.modelos import ErroRotina
from tests.apoio import em


def nomes(lista):
    return [s.habito.nome for s in lista.habitos] + [t.nome for t in lista.tarefas]


def test_aws_antes_e_depois_das_21h_soma_dois_dias(rotina):
    aws = rotina.criar_habito("AWS Builder Center com sequência 21h")
    assert rotina.concluir(aws.id, em(28, 20)).sequencia == 1
    resultado = rotina.concluir(aws.id, em(28, 21, 30))
    assert (resultado.dia, resultado.sequencia) == (date(2026, 12, 29), 2)


def test_as_21h_so_o_aws_volta_a_ficar_pendente(rotina):
    aws = rotina.criar_habito("AWS 21h")
    duolingo = rotina.criar_habito("Duolingo")
    for habito in (aws, duolingo):
        rotina.concluir(habito.id, em(28, 15))
    assert nomes(rotina.pendentes(em(28, 20, 59))) == []
    assert nomes(rotina.pendentes(em(28, 21, 0))) == ["AWS"]
    assert nomes(rotina.pendentes(em(29, 0, 0))) == ["AWS", "Duolingo"]


def test_aws_so_perde_a_sequencia_as_21h_do_dia_seguinte(rotina):
    aws = rotina.criar_habito("AWS 21h com sequência")
    rotina.concluir(aws.id, em(28, 15))
    assert rotina.pendentes(em(29, 20, 59)).habitos[0].sequencia == 1
    assert rotina.pendentes(em(29, 21, 0)).habitos[0].sequencia == 0


def test_concluir_habito_duas_vezes_nao_conta_duas(rotina):
    habito = rotina.criar_habito("Duolingo com sequência")
    rotina.concluir(habito.id, em(28))
    with pytest.raises(ErroRotina, match="já estava feito"):
        rotina.concluir(habito.id, em(28, 23))
    assert rotina.todas(em(28)).habitos[0].sequencia == 1


def test_desfazer_habito_preserva_os_dias_anteriores(rotina):
    habito = rotina.criar_habito("Duolingo com sequência")
    rotina.concluir(habito.id, em(27))
    rotina.concluir(habito.id, em(28))
    resultado = rotina.desfazer(habito.id, em(28))
    assert (resultado.feito, resultado.sequencia) == (False, 1)
    with pytest.raises(ErroRotina):
        rotina.desfazer(habito.id, em(28))


def test_tarefa_nao_feita_continua_nos_dias_seguintes(rotina):
    rotina.criar_tarefa("pagar boleto hoje", em(28))
    assert nomes(rotina.pendentes(em(31))) == ["pagar boleto"]


def test_tarefa_sem_data_so_aparece_em_todas(rotina):
    rotina.criar_tarefa("comprar leite", em(28))
    assert nomes(rotina.pendentes(em(28))) == []
    assert nomes(rotina.todas(em(28))) == ["comprar leite"]


def test_tarefa_futura_so_entra_na_lista_no_dia(rotina):
    rotina.criar_tarefa("reunião quarta", em(28))
    assert nomes(rotina.pendentes(em(29, 23, 59))) == []
    assert nomes(rotina.todas(em(28))) == ["reunião"]
    assert nomes(rotina.pendentes(em(30, 0, 0))) == ["reunião"]


def test_tarefa_concluida_some_mas_fica_gravada_e_pode_reabrir(rotina, repo):
    tarefa = rotina.criar_tarefa("comprar leite", em(28))
    rotina.concluir(tarefa.id, em(28, 15))
    assert nomes(rotina.todas(em(28, 16))) == []
    assert repo.buscar(tarefa.id).concluida_em == em(28, 15)
    with pytest.raises(ErroRotina, match="já estava concluída"):
        rotina.concluir(tarefa.id, em(28, 16))
    rotina.desfazer(tarefa.id, em(28, 17))
    assert nomes(rotina.todas(em(28, 17))) == ["comprar leite"]


@pytest.mark.parametrize(
    "texto, nome, data",
    [
        ("pagar luz", "pagar luz", date(2026, 12, 29)),
        ("pagar luz quarta", "pagar luz", date(2026, 12, 30)),
        ("quarta", "pagar boleto", date(2026, 12, 30)),
        ("sem data", "pagar boleto", None),
    ],
)
def test_editar_tarefa_muda_so_o_que_veio(rotina, repo, texto, nome, data):
    tarefa = rotina.criar_tarefa("pagar boleto amanhã", em(28))
    rotina.editar(tarefa.id, texto, em(28))
    salva = repo.buscar(tarefa.id)
    assert (salva.nome, salva.data) == (nome, data)


@pytest.mark.parametrize(
    "texto, nome, virada",
    [
        ("AWS Builder", "AWS Builder", time(21)),
        ("22h", "AWS", time(22)),
        ("0h", "AWS", time(0)),
        ("AWS Builder 22h", "AWS Builder", time(22)),
    ],
)
def test_editar_habito_muda_so_o_que_veio(rotina, repo, texto, nome, virada):
    habito = rotina.criar_habito("AWS 21h")
    rotina.editar(habito.id, texto, em(28))
    salvo = repo.buscar(habito.id)
    assert (salvo.nome, salvo.virada) == (nome, virada)


def test_apagar(rotina):
    tarefa = rotina.criar_tarefa("comprar leite", em(28))
    rotina.apagar(tarefa.id)
    assert nomes(rotina.todas(em(28))) == []


def test_item_inexistente(rotina):
    for acao in (
        lambda: rotina.concluir(99, em(28)),
        lambda: rotina.desfazer(99, em(28)),
        lambda: rotina.editar(99, "x", em(28)),
        lambda: rotina.apagar(99),
    ):
        with pytest.raises(ErroRotina, match="Não achei o item 99"):
            acao()


def test_nome_obrigatorio(rotina):
    with pytest.raises(ErroRotina):
        rotina.criar_tarefa("amanhã", em(28))
    with pytest.raises(ErroRotina):
        rotina.criar_habito("21h")


def test_habitos_juntos_dividem_a_sequencia_mas_nao_a_pendencia(rotina):
    a, b = rotina.criar_habito("Espanhol"), rotina.criar_habito("Inglês")
    rotina.concluir(a.id, em(26))
    rotina.concluir(b.id, em(27))
    assert rotina.juntar(a.id, b.id, em(28)).sequencia == 2
    rotina.concluir(b.id, em(28))
    lista = rotina.todas(em(28)).habitos
    assert [(s.sequencia, s.feito) for s in lista] == [(3, False), (3, True)]
    assert nomes(rotina.pendentes(em(28))) == ["Espanhol"]
    rotina.editar(a.id, "Español", em(28))
    assert rotina.todas(em(28)).habitos[0].sequencia == 3
    assert rotina.separar(a.id, em(28)).sequencia == 0


def test_juntar_grupos_leva_todos_e_recusa_o_que_nao_faz_sentido(rotina):
    ids = [rotina.criar_habito(nome).id for nome in "abcd"]
    tarefa = rotina.criar_tarefa("leite", em(28))
    rotina.juntar(ids[0], ids[1], em(28))
    rotina.juntar(ids[2], ids[3], em(28))
    rotina.juntar(ids[1], ids[2], em(28))
    assert {s.habito.grupo for s in rotina.todas(em(28)).habitos} == {ids[0]}
    for par in ((ids[0], ids[0]), (ids[0], tarefa.id), (ids[0], 99)):
        with pytest.raises(ErroRotina):
            rotina.juntar(*par, em(28))


def test_habito_vira_tarefa_e_volta(rotina, repo):
    habito = rotina.criar_habito("estudar inglês 21h")
    aberta = rotina.virar_tarefa(habito.id, em(28))
    assert (aberta.id, aberta.data, aberta.concluida_em) == (habito.id, date(2026, 12, 28), None)
    assert repo.listar_tarefas_abertas() == [aberta] and repo.listar_habitos() == []
    rotina.concluir(habito.id, em(28))
    de_volta = rotina.virar_habito(habito.id, em(28, 15))
    assert repo.listar_habitos() == [de_volta]
    assert rotina.todas(em(28)).habitos[0].feito


def test_habito_feito_hoje_vira_tarefa_concluida(rotina, repo):
    habito = rotina.criar_habito("estudar inglês")
    rotina.concluir(habito.id, em(28))
    rotina.virar_tarefa(habito.id, em(28, 15))
    assert repo.buscar(habito.id).concluida_em == em(28, 15)
    assert repo.conclusoes(habito.id) == set()


def test_habito_com_historico_nao_vira_tarefa(rotina, repo):
    habito = rotina.criar_habito("Duolingo")
    rotina.concluir(habito.id, em(27))
    with pytest.raises(ErroRotina, match="seriam perdidos"):
        rotina.virar_tarefa(habito.id, em(28))
    assert repo.listar_habitos() == [habito]


def test_nao_cria_item_repetido(rotina):
    rotina.criar_tarefa("Comprar pão quinta", em(28))
    rotina.criar_habito("Duolingo inglês")
    with pytest.raises(ErroRotina, match="é o item 1"):
        rotina.criar_tarefa_com_data("comprar  PÃO", date(2026, 12, 31))
    with pytest.raises(ErroRotina, match="é o item 2"):
        rotina.criar_habito("duolingo ingles 21h")
    rotina.criar_tarefa("comprar pão sexta", em(28))
    rotina.concluir(1, em(28))
    rotina.criar_tarefa("comprar pão quinta", em(28))
    assert len(rotina.todas(em(28)).tarefas) == 2


def test_so_conta_sequencia_quem_pediu(rotina, repo):
    sem, com = rotina.criar_habito("Claude"), rotina.criar_habito("Duolingo com sequência")
    assert (sem.nome, com.nome) == ("Claude", "Duolingo")
    for habito in (sem, com):
        rotina.concluir(habito.id, em(27))
    assert [s.sequencia for s in rotina.todas(em(28)).habitos] == [None, 1]
    # Ligar depois aproveita os dias já feitos, e renomear não desliga.
    rotina.editar(sem.id, "com sequência", em(28))
    rotina.editar(com.id, "sem sequencia", em(28))
    rotina.editar(sem.id, "Inglês", em(28))
    assert [s.sequencia for s in rotina.todas(em(28)).habitos] == [1, None]
    tarefa = rotina.criar_tarefa("leite", em(28))
    with pytest.raises(ErroRotina, match="Só hábitos"):
        rotina.alterar(tarefa.id, sequencia=True)


def test_definir_sequencia_aumenta_e_diminui_sem_mudar_o_dia_atual(rotina):
    habito = rotina.criar_habito("AWS 21h com sequência")
    for dias in (3, 0, 5, 2):
        situacao = rotina.definir_sequencia(habito.id, dias, em(28))
        assert (situacao.sequencia, situacao.feito) == (dias, False)
    rotina.concluir(habito.id, em(28))
    for dias in (1, 4, 2):
        situacao = rotina.definir_sequencia(habito.id, dias, em(28))
        assert (situacao.sequencia, situacao.feito) == (dias, True)
    for dias in (0, -1, 1001):
        with pytest.raises(ErroRotina):
            rotina.definir_sequencia(habito.id, dias, em(28))


def test_definir_sequencia_de_habitos_juntos(rotina):
    a, b = rotina.criar_habito("a"), rotina.criar_habito("b")
    rotina.juntar(a.id, b.id, em(28))
    rotina.definir_sequencia(a.id, 5, em(28))
    rotina.concluir(b.id, em(28))
    assert rotina.definir_sequencia(a.id, 3, em(28)).sequencia == 3
    assert [(s.sequencia, s.feito) for s in rotina.todas(em(28)).habitos] == [(3, False), (3, True)]


def test_concluir_sem_somar(rotina):
    habito = rotina.criar_habito("AWS com sequência 21h")
    rotina.definir_sequencia(habito.id, 3, em(28))
    situacao = rotina.concluir_sem_somar(habito.id, em(28))
    assert (situacao.sequencia, situacao.feito) == (3, True)
    with pytest.raises(ErroRotina, match="/sequencia 1"):
        rotina.concluir_sem_somar(habito.id, em(28))
    assert rotina.todas(em(28)).habitos[0].sequencia == 3
