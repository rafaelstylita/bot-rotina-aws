import json

import pytest

from rotina.comandos import Resposta
from rotina.formato import sem_formato
from rotina.lambda_handler import Bot
from rotina.servico import Rotina
from rotina.telegram import ErroTelegram, _dividir
from tests.apoio import em

DONO = 42


class TelegramFalso:
    def __init__(self):
        self.enviados, self.chamadas, self.falhar_em = [], [], None

    def enviar(self, chat_id, texto, botoes=None):
        assert chat_id == DONO
        self.enviados.append((sem_formato(texto), botoes))

    def chamar(self, metodo, **dados):
        if metodo == self.falhar_em:
            raise ErroTelegram(metodo)
        self.chamadas.append((metodo, dados))


class Cenario:
    def __init__(self, repo):
        self.rotina = Rotina(repo)
        self.telegram = TelegramFalso()
        self.bot = Bot(repo, self.telegram, DONO, "segredo", None)
        self._ultimo = 0

    def post(self, novidade, agora=em(28), segredo="segredo"):
        self._ultimo += 1
        evento = {
            "headers": {"x-telegram-bot-api-secret-token": segredo},
            "body": json.dumps({"update_id": self._ultimo, **novidade}),
        }
        return self.bot.receber(evento, agora)["statusCode"]

    def mensagem(self, texto, de=DONO, chat=DONO, **opcoes):
        conteudo = {"from": {"id": de}, "chat": {"id": chat}, "text": texto}
        extra = {"update_id": opcoes.pop("update_id")} if "update_id" in opcoes else {}
        return self.post({"message": conteudo, **extra}, **opcoes)

    def clique(self, dados, teclado, agora):
        mensagem = {
            "message_id": 9, "chat": {"id": DONO},
            "reply_markup": {"inline_keyboard": teclado},
        }
        clique = {"id": "c", "from": {"id": DONO}, "data": dados, "message": mensagem}
        return self.post({"callback_query": clique}, agora)

    @property
    def textos(self):
        return [texto for texto, _ in self.telegram.enviados]


@pytest.fixture
def c(repo_dynamodb):
    return Cenario(repo_dynamodb)


def test_responde_ao_dono(c):
    assert c.mensagem("/tarefa boleto hoje") == 200
    assert c.textos == ["➕ Tarefa criada\n1. boleto · segunda, 28/12"]


def test_ignora_estranhos_grupos_e_segredo_errado(c):
    assert c.mensagem("/tarefa x", segredo="errado") == 403
    assert c.bot.receber({}, em(28))["statusCode"] == 403
    assert c.mensagem("/tarefa x", de=1, chat=1) == 200
    assert c.mensagem("/tarefa x", chat=-100) == 200
    assert c.post({"edited_message": {}}) == 200
    assert c.textos == [] and c.rotina.todas(em(28)).tarefas == []


def test_mensagem_repetida_cria_uma_tarefa_so(c):
    c.mensagem("/tarefa x", update_id=500)
    c.mensagem("/tarefa x", update_id=500)
    assert len(c.rotina.todas(em(28)).tarefas) == 1


def test_mensagem_sem_texto(c):
    c.post({"message": {"from": {"id": DONO}, "chat": {"id": DONO}, "photo": []}})
    assert "só entendo texto" in c.textos[0]


def test_aviso_com_botao_conclui_e_para_de_avisar(c):
    c.rotina.criar_habito("Duolingo")
    c.rotina.criar_tarefa("boleto hoje", em(28))
    c.bot.avisar(em(28, 8))
    texto, botoes = c.telegram.enviados.pop()
    assert texto.startswith("☀️ Bom dia! Hoje · segunda, 28/12")
    assert [linha[0]["callback_data"] for linha in botoes] == ["feito:1:2026-12-28", "feito:2"]

    c.clique("feito:1:2026-12-28", botoes, em(28, 9))
    assert "✅ 1. Duolingo" in c.textos[-1]
    metodo, dados = c.telegram.chamadas[-1]
    assert metodo == "editMessageReplyMarkup"
    assert dados["reply_markup"]["inline_keyboard"] == [botoes[1]]

    c.clique("feito:2", botoes[1:], em(28, 9))
    c.telegram.enviados.clear()
    for hora in range(10, 24):
        c.bot.avisar(em(28, hora))
    assert c.textos == []


def test_botao_de_ontem_nao_marca_hoje(c):
    c.rotina.criar_habito("Duolingo")
    c.clique("feito:1:2026-12-28", [], em(29, 9))
    assert "é de outro dia" in c.textos[0]
    assert not c.rotina.todas(em(29, 9)).habitos[0].feito


def test_botao_desconhecido_e_item_apagado(c):
    c.clique("xyz", [], em(28))
    c.clique("feito:77", [], em(28))
    assert "Não reconheci" in c.textos[0] and "Não achei o item 77" in c.textos[1]


def test_falha_ao_atualizar_botao_nao_desfaz_a_conclusao(c):
    c.rotina.criar_habito("Duolingo")
    c.telegram.falhar_em = "answerCallbackQuery"
    assert c.clique("feito:1:2026-12-28", [], em(28)) == 200
    assert len(c.textos) == 1 and c.rotina.todas(em(28)).habitos[0].feito


def test_erro_inesperado_responde_200_e_avisa(c):
    def quebrar(*_):
        raise RuntimeError

    c.bot._interpretar = quebrar
    assert c.mensagem("oi") == 200
    assert "Algo deu errado" in c.textos[0]


def test_texto_longo_e_dividido_sem_perder_linhas():
    linhas = [f"linha {n}" for n in range(1000)]
    partes = _dividir("\n".join(linhas))
    assert len(partes) > 1 and all(len(p) <= 4000 for p in partes)
    assert "\n".join(partes).split("\n") == linhas


def test_lista_de_hoje_tem_botao_que_funciona(c):
    c.rotina.criar_habito("Duolingo")
    c.rotina.criar_tarefa("boleto hoje", em(28))
    c.mensagem("/hoje")
    botoes = c.telegram.enviados[-1][1]
    assert [linha[0]["text"] for linha in botoes] == ["✅ Duolingo", "✅ boleto"]
    c.clique(botoes[1][0]["callback_data"], botoes, em(28))
    assert "✅ 2. boleto" in c.textos[-1]


def test_outras_respostas_nao_tem_botao(c):
    c.mensagem("/hoje")
    c.mensagem("/tarefa boleto hoje")
    c.mensagem("/todas")
    assert [botoes for _, botoes in c.telegram.enviados] == [None, None, None]


def test_apagar_por_texto_livre_so_depois_do_botao(c):
    tarefa = c.rotina.criar_tarefa("comprar pão", em(28))
    c.bot._interpretar = lambda *_: Resposta("Apagar?", apagar=(tarefa,))
    c.mensagem("apague a compra do pão")
    botoes = c.telegram.enviados[-1][1]
    assert botoes[0][0]["callback_data"] == "apagar:1"
    assert c.rotina.todas(em(28)).tarefas == [tarefa]
    c.clique("apagar:1", botoes, em(28))
    assert "🗑️ Apagado\n1. comprar pão" in c.textos[-1]
    assert c.rotina.todas(em(28)).tarefas == []
    c.clique("apagar:1", botoes, em(28))
    assert "Não achei o item 1" in c.textos[-1]
