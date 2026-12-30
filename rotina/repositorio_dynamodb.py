"""O contrato do banco implementado em DynamoDB, em uma tabela só.

pk                sk            o que guarda
ITENS             000000001     um hábito ou uma tarefa
CONCLUSOES#1      2026-12-29    o hábito 1 foi feito neste dia
CONTADOR          -             o último número usado
MENSAGEM#123      -             mensagem do Telegram já recebida (expira sozinha)
"""

from datetime import date, datetime, time, timedelta

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from rotina.modelos import Habito, Item, Tarefa

_VALIDADE_DA_MENSAGEM = timedelta(days=2)


class RepositorioDynamoDB:
    def __init__(self, tabela):
        """Recebe a tabela: boto3.resource("dynamodb").Table(nome)."""
        self._tabela = tabela

    def criar_habito(
        self, nome: str, virada: time, conta_sequencia: bool = False
    ) -> Habito:
        habito = Habito(
            self._proximo_numero(), nome, virada, conta_sequencia=conta_sequencia
        )
        self._tabela.put_item(Item=_para_registro(habito))
        return habito

    def criar_tarefa(self, nome: str, data: date | None) -> Tarefa:
        tarefa = Tarefa(self._proximo_numero(), nome, data)
        self._tabela.put_item(Item=_para_registro(tarefa))
        return tarefa

    def buscar(self, item_id: int) -> Item | None:
        resposta = self._tabela.get_item(Key=_chave(item_id), ConsistentRead=True)
        return _para_item(resposta["Item"]) if "Item" in resposta else None

    def listar_habitos(self) -> list[Habito]:
        return [item for item in self._listar() if isinstance(item, Habito)]

    def listar_tarefas_abertas(self) -> list[Tarefa]:
        return [
            item for item in self._listar()
            if isinstance(item, Tarefa) and item.concluida_em is None
        ]

    def salvar(self, item: Item) -> None:
        self._gravar_se(_para_registro(item), Attr("pk").exists())

    def apagar(self, item_id: int) -> None:
        dias = self.conclusoes(item_id)
        with self._tabela.batch_writer() as lote:
            for dia in dias:
                lote.delete_item(Key=_chave_conclusao(item_id, dia))
            lote.delete_item(Key=_chave(item_id))

    def conclusoes(self, habito_id: int) -> set[date]:
        registros = self._consultar(f"CONCLUSOES#{habito_id}")
        return {date.fromisoformat(registro["sk"]) for registro in registros}

    def marcar(self, habito_id: int, dia: date) -> None:
        self._tabela.put_item(Item=_chave_conclusao(habito_id, dia))

    def desmarcar(self, habito_id: int, dia: date) -> None:
        self._tabela.delete_item(Key=_chave_conclusao(habito_id, dia))

    def registrar_mensagem(self, mensagem_id: int, agora: datetime) -> bool:
        """Devolve False se a mensagem já tinha chegado: o Telegram às vezes repete."""
        return self._gravar_se(
            {
                "pk": f"MENSAGEM#{mensagem_id}",
                "sk": "-",
                "expira_em": int((agora + _VALIDADE_DA_MENSAGEM).timestamp()),
            },
            Attr("pk").not_exists(),
        )

    def importar(
        self, itens: list[Item], conclusoes: dict[int, set[date]], ultimo_numero: int
    ) -> None:
        """Copia os dados de outro banco, mantendo os números. Exige tabela sem itens."""
        if self._listar():
            raise ValueError("A tabela já tem itens. Nada foi importado.")
        with self._tabela.batch_writer() as lote:
            for item in itens:
                lote.put_item(Item=_para_registro(item))
            for habito_id, dias in conclusoes.items():
                for dia in dias:
                    lote.put_item(Item=_chave_conclusao(habito_id, dia))
        self._proximo_numero(ultimo_numero)

    def _proximo_numero(self, soma: int = 1) -> int:
        # ADD é atômico: duas mensagens ao mesmo tempo nunca recebem o mesmo número.
        resposta = self._tabela.update_item(
            Key={"pk": "CONTADOR", "sk": "-"},
            UpdateExpression="ADD ultimo :soma",
            ExpressionAttributeValues={":soma": soma},
            ReturnValues="UPDATED_NEW",
        )
        return int(resposta["Attributes"]["ultimo"])

    def _listar(self) -> list[Item]:
        return [_para_item(registro) for registro in self._consultar("ITENS")]

    def _consultar(self, pk: str) -> list[dict]:
        filtro = {"KeyConditionExpression": Key("pk").eq(pk), "ConsistentRead": True}
        resposta = self._tabela.query(**filtro)
        registros = resposta["Items"]
        while "LastEvaluatedKey" in resposta:
            resposta = self._tabela.query(
                **filtro, ExclusiveStartKey=resposta["LastEvaluatedKey"]
            )
            registros += resposta["Items"]
        return registros

    def _gravar_se(self, registro: dict, condicao) -> bool:
        try:
            self._tabela.put_item(Item=registro, ConditionExpression=condicao)
        except ClientError as erro:
            if erro.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True


def _chave(item_id: int) -> dict:
    return {"pk": "ITENS", "sk": f"{item_id:09d}"}


def _chave_conclusao(habito_id: int, dia: date) -> dict:
    return {"pk": f"CONCLUSOES#{habito_id}", "sk": dia.isoformat()}


def _para_registro(item: Item) -> dict:
    registro = {**_chave(item.id), "nome": item.nome}
    if isinstance(item, Habito):
        registro |= {"tipo": "habito", "virada": item.virada.isoformat()}
        if item.grupo:
            registro["grupo"] = item.grupo
        if item.conta_sequencia:
            registro["sequencia"] = True
        return registro
    registro["tipo"] = "tarefa"
    if item.data:
        registro["data"] = item.data.isoformat()
    if item.concluida_em:
        registro["concluida_em"] = item.concluida_em.isoformat()
    return registro


def _para_item(registro: dict) -> Item:
    item_id, nome = int(registro["sk"]), registro["nome"]
    if registro["tipo"] == "habito":
        grupo = int(registro["grupo"]) if "grupo" in registro else None
        return Habito(
            item_id,
            nome,
            time.fromisoformat(registro["virada"]),
            grupo,
            registro.get("sequencia", False),
        )
    data, concluida_em = registro.get("data"), registro.get("concluida_em")
    return Tarefa(
        item_id,
        nome,
        date.fromisoformat(data) if data else None,
        datetime.fromisoformat(concluida_em) if concluida_em else None,
    )
