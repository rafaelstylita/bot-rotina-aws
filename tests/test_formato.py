from rotina.formato import negrito, para_html, para_terminal, sem_formato
from rotina.telegram import Telegram


def test_cada_interface_recebe_o_seu_negrito():
    texto = negrito("Hoje") + " a"
    assert para_html(texto) == "<b>Hoje</b> a"
    assert para_terminal(texto) == "\033[1mHoje\033[0m a"
    assert sem_formato(texto) == "Hoje a"


def test_texto_do_usuario_nunca_quebra_o_html():
    assert para_html(negrito("a < b & <b>c")) == "<b>a &lt; b &amp; &lt;b&gt;c</b>"
    assert para_html("solta \x03 marca \x02\x02") == "solta  marca "
    assert para_html("\x02abre\nfecha\x03") == "abre\nfecha"


def test_telegram_recebe_html_e_botoes_so_no_fim(monkeypatch):
    chamadas = []
    monkeypatch.setattr(Telegram, "chamar", lambda self, m, **dados: chamadas.append(dados))
    Telegram("x").enviar(1, negrito("Título") + "\n" + "linha\n" * 900, [["botão"]])
    assert len(chamadas) == 2 and chamadas[0]["text"].startswith("<b>Título</b>")
    assert all(c["parse_mode"] == "HTML" for c in chamadas)
    assert ["reply_markup" in c for c in chamadas] == [False, True]
