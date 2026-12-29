import pytest

from rotina.comandos import AJUDA, Resposta, responder
from rotina.formato import sem_formato
from tests.apoio import em


@pytest.fixture
def enviar(rotina):
    return lambda texto, agora=em(28): sem_formato(responder(texto, rotina, agora).texto)


def test_texto_livre_vira_tarefa(enviar):
    assert enviar("pagar boleto sexta") == "➕ Tarefa criada\n1. pagar boleto · sexta, 01/01"


def test_lista_de_hoje(enviar):
    enviar("/habito AWS 21h")
    enviar("/concluir 1", em(28, 15))
    enviar("pagar boleto hoje")
    assert enviar("/hoje", em(29, 21)) == (
        "📅 Hoje · terça, 29/12\n\n"
        "🔁 Hábitos\n1. AWS · já conta para quarta, 30/12\n\n"
        "📌 Tarefas\n2. pagar boleto · ⚠️ atrasada, era segunda, 28/12"
    )


def test_todas_mostra_habito_feito_e_tarefa_futura(enviar):
    enviar("/habito Duolingo")
    enviar("/concluir 1")
    enviar("reunião sexta")
    resposta = enviar("/todas")
    assert "1. Duolingo · 🔥 1 dia ✅" in resposta
    assert "2. reunião · sexta, 01/01" in resposta
    assert enviar("/hoje") == "🎉 Hoje · segunda, 28/12\nNada pendente."


def test_concluir_desfazer_editar_e_apagar(enviar):
    enviar("/habito AWS 21h")
    assert enviar("/concluir 1", em(28, 21)) == (
        "✅ 1. AWS\n🔥 1 dia · vale para terça, 29/12"
    )
    assert "🔥 0 dias" in enviar("/desfazer 1", em(28, 22))
    assert enviar("/editar 1 AWS Builder") == "✏️ Editado\n1. AWS Builder · vira às 21:00"
    assert enviar("/apagar 1") == "🗑️ Apagado\n1. AWS Builder · vira às 21:00"
    assert enviar("/todas") == "Nenhum hábito nem tarefa aberta."


@pytest.mark.parametrize(
    "texto", ["/concluir", "/concluir abc", "/concluir -1", "/apagar 1 2", "/editar", "/concluir " + "9" * 30]
)
def test_numero_invalido(enviar, texto):
    assert enviar(texto) == "Diga o número do item. Ex.: /concluir 3"


def test_outros_erros_viram_mensagem(enviar):
    enviar("comprar leite")
    assert "Não achei o item 99" in enviar("/concluir 99")
    assert "Faltou o novo texto" in enviar("/editar 1")
    assert "Faltou o nome" in enviar("/habito")
    assert "Horário inválido" in enviar("/habito AWS 25h")
    assert "Faltou dizer qual é a tarefa" in enviar("amanhã")
    assert "Não conheço o comando /xyz" in enviar("/xyz")


def test_ajuda(enviar):
    assert enviar("/ajuda") == enviar("  ") == sem_formato(AJUDA)


def test_tarefa_por_comando_e_nome_do_bot_no_comando(enviar):
    esperado = "➕ Tarefa criada\n1. pagar boleto · sexta, 01/01"
    assert enviar("/tarefa@meu_bot pagar boleto sexta") == esperado


def test_so_texto_livre_passa_pelo_interprete(rotina):
    def interpretar(texto, rotina, agora):
        return Resposta(f"IA: {texto}")

    assert responder("já fiz", rotina, em(28), interpretar).texto == "IA: já fiz"
    assert "Nada pendente" in responder("/hoje", rotina, em(28), interpretar).texto
    assert "Escreva do seu jeito" in responder("/start", rotina, em(28), interpretar).texto


def test_juntar_e_separar(enviar):
    enviar("/habito Espanhol")
    enviar("/habito Inglês")
    enviar("/concluir 1")
    assert enviar("/juntar 2 1") == "🔗 Agora dividem a sequência\n🔥 1 dia"
    assert enviar("/separar 2") == "✂️ Sequência própria\n🔥 0 dias"
    assert "Diga o número" in enviar("/juntar 2")
