import pytest

from rotina.repositorio_sqlite import RepositorioSQLite
from rotina.servico import Rotina


@pytest.fixture
def repo():
    repositorio = RepositorioSQLite(":memory:")
    yield repositorio
    repositorio.fechar()


@pytest.fixture
def rotina(repo):
    return Rotina(repo)
