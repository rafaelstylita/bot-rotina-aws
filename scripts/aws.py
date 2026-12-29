"""O que os scripts têm em comum: nomes e saídas da stack."""

import sys

import boto3

REGIAO = "us-east-2"
STACK = "bot-rotina"
PARAMETRO_TOKEN = "/bot-rotina/telegram-token"
PARAMETRO_SEGREDO = "/bot-rotina/webhook-segredo"


def saidas_da_stack() -> dict[str, str]:
    stacks = boto3.client("cloudformation", REGIAO).describe_stacks(StackName=STACK)
    return {s["OutputKey"]: s["OutputValue"] for s in stacks["Stacks"][0]["Outputs"]}


def confirmar_conta() -> None:
    """Mostra a conta em uso, para nada ser gravado no lugar errado."""
    quem = boto3.client("sts", REGIAO).get_caller_identity()
    print(f"Conta AWS: {quem['Account']} ({quem['Arn']}), região {REGIAO}")
    if input("É essa mesmo? [s/N] ").strip().lower() != "s":
        sys.exit("Cancelado. Nada foi alterado.")
