import sqlite3
from dataclasses import replace
from datetime import date, time

import pytest

from rotina.repositorio_sqlite import RepositorioSQLite
from scripts.migrar import migrar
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


def test_itens_voltam_iguais(repo):
    habito = repo.criar_habito("AWS", time(21, 30))
    tarefa = repo.criar_tarefa("boleto", date(2027, 1, 1))
    concluida = replace(repo.criar_tarefa("leite", None), concluida_em=em(28))
    repo.salvar(concluida)
    assert [habito.id, tarefa.id, concluida.id] == [1, 2, 3]
    assert repo.listar_habitos() == [habito]
    assert repo.listar_tarefas_abertas() == [tarefa]
    assert repo.buscar(concluida.id) == concluida


def test_salvar_nao_recria_item_apagado(repo):
    tarefa = repo.criar_tarefa("leite", None)
    repo.apagar(tarefa.id)
    repo.salvar(tarefa)
    assert repo.buscar(tarefa.id) is None


def test_mensagem_repetida_e_reconhecida(repo_dynamodb):
    assert repo_dynamodb.registrar_mensagem(7, em(28)) is True
    assert repo_dynamodb.registrar_mensagem(7, em(28)) is False


def test_migrar_mantem_numeros_e_sequencias(repo_sqlite, repo_dynamodb):
    habito = repo_sqlite.criar_habito("Duolingo", time(0))
    repo_sqlite.marcar(habito.id, date(2026, 12, 28))
    feita = replace(repo_sqlite.criar_tarefa("leite", None), concluida_em=em(28))
    repo_sqlite.salvar(feita)
    repo_sqlite.apagar(repo_sqlite.criar_tarefa("engano", None).id)

    assert migrar(repo_sqlite, repo_dynamodb) == 2
    assert repo_dynamodb.listar_habitos() == [habito]
    assert repo_dynamodb.conclusoes(habito.id) == {date(2026, 12, 28)}
    assert repo_dynamodb.buscar(feita.id) == feita
    with pytest.raises(ValueError, match="já tem itens"):
        migrar(repo_sqlite, repo_dynamodb)
    assert repo_dynamodb.criar_tarefa("nova", None).id == 4


def test_banco_antigo_ganha_as_colunas_novas(tmp_path):
    caminho = tmp_path / "antigo.db"
    antigo = sqlite3.connect(caminho)
    antigo.executescript(
        "CREATE TABLE itens (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, nome TEXT,"
        " virada TEXT, data TEXT, concluida_em TEXT);"
        "INSERT INTO itens (tipo, nome, virada) VALUES ('habito', 'Duolingo', '00:00:00');"
    )
    antigo.close()
    repo = RepositorioSQLite(caminho)
    antigo = repo.listar_habitos()[0]
    assert antigo.grupo is None and antigo.conta_sequencia
    assert not repo.criar_habito("Claude", time(0)).conta_sequencia
    repo.fechar()


def test_sequencia_e_gravada(repo):
    com = repo.criar_habito("AWS", time(21), True)
    sem = repo.criar_habito("Claude", time(0))
    assert repo.listar_habitos() == [com, sem]
    repo.salvar(replace(com, conta_sequencia=False))
    repo.salvar(replace(sem, conta_sequencia=True))
    assert [h.conta_sequencia for h in repo.listar_habitos()] == [False, True]
