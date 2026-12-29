import boto3
import pytest
from moto import mock_aws

from rotina.repositorio_dynamodb import RepositorioDynamoDB
from rotina.repositorio_sqlite import RepositorioSQLite
from rotina.servico import Rotina


@pytest.fixture
def repo_dynamodb(monkeypatch):
    # Credenciais falsas: mesmo com um erro no teste, nada chega à conta real.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "teste")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "teste")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield RepositorioDynamoDB(
            boto3.resource("dynamodb", "us-east-1").create_table(
                TableName="teste",
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[
                    {"AttributeName": "pk", "AttributeType": "S"},
                    {"AttributeName": "sk", "AttributeType": "S"},
                ],
                KeySchema=[
                    {"AttributeName": "pk", "KeyType": "HASH"},
                    {"AttributeName": "sk", "KeyType": "RANGE"},
                ],
            )
        )


@pytest.fixture
def repo_sqlite():
    repositorio = RepositorioSQLite(":memory:")
    yield repositorio
    repositorio.fechar()


@pytest.fixture(params=["sqlite", "dynamodb"])
def repo(request):
    """Todo teste que usa o banco roda nos dois: o contrato é o mesmo."""
    return request.getfixturevalue(f"repo_{request.param}")


@pytest.fixture
def rotina(repo):
    return Rotina(repo)
