from dataclasses import replace
from datetime import date, time

from rotina.repositorio_sqlite import RepositorioSQLite
from tests.apoio import em


def test_itens_voltam_iguais_depois_de_reabrir_o_banco(tmp_path):
    caminho = tmp_path / "teste.db"
    repo = RepositorioSQLite(caminho)
    habito = repo.criar_habito("AWS", time(21))
    tarefa = repo.criar_tarefa("boleto", date(2027, 1, 1))
    concluida = replace(repo.criar_tarefa("leite", None), concluida_em=em(28))
    repo.salvar(concluida)
    repo.marcar(habito.id, date(2026, 12, 28))
    repo.fechar()

    repo = RepositorioSQLite(caminho)
    assert repo.listar_habitos() == [habito]
    assert repo.listar_tarefas_abertas() == [tarefa]
    assert repo.buscar(concluida.id) == concluida
    assert repo.conclusoes(habito.id) == {date(2026, 12, 28)}
    repo.fechar()


def test_marcar_duas_vezes_nao_duplica(repo):
    habito = repo.criar_habito("AWS", time(21))
    repo.marcar(habito.id, date(2026, 12, 28))
    repo.marcar(habito.id, date(2026, 12, 28))
    repo.desmarcar(habito.id, date(2026, 12, 28))
    assert repo.conclusoes(habito.id) == set()


def test_apagar_leva_as_conclusoes_e_nao_reutiliza_o_numero(repo):
    habito = repo.criar_habito("AWS", time(21))
    repo.marcar(habito.id, date(2026, 12, 28))
    repo.apagar(habito.id)
    assert repo.buscar(habito.id) is None
    assert repo.conclusoes(habito.id) == set()
    assert repo.criar_tarefa("leite", None).id != habito.id
