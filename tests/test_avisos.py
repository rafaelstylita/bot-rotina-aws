import pytest

from rotina.avisos import montar_aviso
from tests.apoio import em

HABITOS = {8, 10, 12, 14, 16, 18, 19, 20, 21, 22, 23}
TAREFAS = {8, 11, 14, 17, 20, 23}


@pytest.mark.parametrize("hora", range(24))
def test_cada_hora_avisa_so_o_que_deve(rotina, hora):
    rotina.criar_habito("Duolingo")
    rotina.criar_tarefa("atrasada hoje", em(28))
    rotina.criar_tarefa("de hoje amanhã", em(28))
    rotina.criar_tarefa("sem data", em(28))
    rotina.criar_tarefa("futura quinta", em(28))
    aviso = montar_aviso(rotina, em(29, hora))
    habitos = [s.habito.nome for s in aviso.habitos] if aviso else []
    tarefas = [t.nome for t in aviso.tarefas] if aviso else []
    assert habitos == (["Duolingo"] if hora in HABITOS else [])
    assert tarefas == (["atrasada", "de hoje"] if hora in TAREFAS else [])


def test_item_feito_para_de_avisar_e_habito_volta_no_dia_seguinte(rotina):
    habito = rotina.criar_habito("Duolingo")
    tarefa = rotina.criar_tarefa("boleto hoje", em(28))
    rotina.concluir(habito.id, em(28, 9))
    assert not montar_aviso(rotina, em(28, 14)).habitos
    rotina.concluir(tarefa.id, em(28, 15))
    assert montar_aviso(rotina, em(28, 20)) is None
    amanha = montar_aviso(rotina, em(29, 8))
    assert len(amanha.habitos) == 1 and not amanha.tarefas


def test_habito_que_vira_as_21h_para_de_avisar_na_virada(rotina):
    rotina.criar_habito("AWS 21h")
    assert montar_aviso(rotina, em(28, 20)).habitos
    assert montar_aviso(rotina, em(28, 21)) is None
    assert montar_aviso(rotina, em(28, 23)) is None
    assert montar_aviso(rotina, em(29, 8)).habitos
