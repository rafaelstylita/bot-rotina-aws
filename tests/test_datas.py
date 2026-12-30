from datetime import date, datetime, time, timezone

import pytest

from rotina import datas
from rotina.datas import calcular_sequencia, dia_do_habito, extrair_data, extrair_virada
from rotina.modelos import ErroRotina
from tests.apoio import em

SEGUNDA = date(2026, 12, 28)
MEIA_NOITE, NOVE_DA_NOITE = time(0), time(21)


@pytest.mark.parametrize(
    "agora, virada, esperado",
    [
        (em(28, 20, 59), NOVE_DA_NOITE, date(2026, 12, 28)),
        (em(28, 21, 0), NOVE_DA_NOITE, date(2026, 12, 29)),
        (em(28, 23, 59), NOVE_DA_NOITE, date(2026, 12, 29)),
        (em(29, 0, 0), NOVE_DA_NOITE, date(2026, 12, 29)),
        (em(28, 21, 0), MEIA_NOITE, date(2026, 12, 28)),
        (em(28, 23, 59), MEIA_NOITE, date(2026, 12, 28)),
        (em(29, 0, 0), MEIA_NOITE, date(2026, 12, 29)),
        # Virada do mês e do ano
        (em(30, 21, 0, mes=11), NOVE_DA_NOITE, date(2026, 12, 1)),
        (em(31, 20, 59), NOVE_DA_NOITE, date(2026, 12, 31)),
        (em(31, 21, 0), NOVE_DA_NOITE, date(2027, 1, 1)),
        # Virada de madrugada prolonga o dia anterior
        (em(29, 2, 59), time(3), date(2026, 12, 28)),
        (em(29, 3, 0), time(3), date(2026, 12, 29)),
    ],
)
def test_dia_do_habito(agora, virada, esperado):
    assert dia_do_habito(agora, virada) == esperado


def test_dia_do_habito_converte_utc_para_sao_paulo():
    # O Lambda roda em UTC: 00h00 UTC do dia 29 são 21h00 do dia 28 em São Paulo.
    agora = datetime(2026, 12, 29, 0, 0, tzinfo=timezone.utc)
    assert dia_do_habito(agora, MEIA_NOITE) == date(2026, 12, 28)
    assert dia_do_habito(agora, NOVE_DA_NOITE) == date(2026, 12, 29)


@pytest.mark.parametrize(
    "dias_feitos, esperado",
    [
        ([], 0),
        ([28], 1),
        ([26, 27, 28], 3),
        ([26, 27], 2),  # hoje pendente não zera
        ([25, 26], 0),  # ontem em branco zera
        ([24, 25, 27, 28], 2),  # só conta depois do buraco
    ],
)
def test_sequencia(dias_feitos, esperado):
    conclusoes = {date(2026, 12, dia) for dia in dias_feitos}
    assert calcular_sequencia(conclusoes, SEGUNDA) == esperado


def test_sequencia_atravessa_o_ano():
    conclusoes = {date(2026, 12, 31), date(2027, 1, 1)}
    assert calcular_sequencia(conclusoes, date(2027, 1, 1)) == 2


@pytest.mark.parametrize(
    "palavra, dia, mes",
    [
        ("hoje", 28, 12),
        ("amanhã", 29, 12),
        ("amanha", 29, 12),
        ("AMANHÃ", 29, 12),
        ("depois de amanhã", 30, 12),
        ("segunda", 4, 1),  # hoje é segunda: vale a da semana que vem
        ("terça", 29, 12),
        ("terca-feira", 29, 12),
        ("quarta", 30, 12),
        ("quinta feira", 31, 12),
        ("sexta-feira", 1, 1),
        ("sábado", 2, 1),
        ("sabado", 2, 1),
        ("domingo", 3, 1),
    ],
)
def test_data_no_comeco_e_no_fim(palavra, dia, mes):
    esperado = ("pagar boleto", date(2027 if mes == 1 else 2026, mes, dia))
    assert extrair_data(f"pagar boleto {palavra}", SEGUNDA) == esperado
    assert extrair_data(f"{palavra} pagar boleto", SEGUNDA) == esperado


@pytest.mark.parametrize(
    "texto, nome",
    [
        ("reunião na sexta", "reunião"),
        ("na sexta, reunião", "reunião"),
        ("comprar pão para sexta", "comprar pão"),
        ("preparar aula de sexta", "preparar aula"),
        ("entregar relatório até sexta.", "entregar relatório"),
    ],
)
def test_preposicao_sai_junto_com_a_data(texto, nome):
    assert extrair_data(texto, SEGUNDA) == (nome, date(2027, 1, 1))


@pytest.mark.parametrize(
    "texto",
    [
        "pedir segunda via do boleto",
        "ligar amanhã para o João",
        "comprar segundas intenções",
        "ver a sextas",
        "comprar leite",
    ],
)
def test_texto_sem_data_fica_intacto(texto):
    assert extrair_data(texto, SEGUNDA) == (texto, None)


def test_texto_so_com_data():
    assert extrair_data("amanhã", SEGUNDA) == ("", date(2026, 12, 29))


def test_acento_decomposto_tambem_e_reconhecido():
    assert extrair_data("ligar amanha\u0303", SEGUNDA) == ("ligar", date(2026, 12, 29))


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("AWS Builder Center 21h", ("AWS Builder Center", time(21))),
        ("AWS às 21h30", ("AWS", time(21, 30))),
        ("AWS 21:30", ("AWS", time(21, 30))),
        ("21h", ("", time(21))),
        ("Ler 10 páginas", ("Ler 10 páginas", None)),
        ("Duolingo inglês", ("Duolingo inglês", None)),
    ],
)
def test_extrair_virada(texto, esperado):
    assert extrair_virada(texto) == esperado


@pytest.mark.parametrize("texto", ["AWS 25h", "AWS 21:75"])
def test_virada_invalida(texto):
    with pytest.raises(ErroRotina):
        extrair_virada(texto)


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Duolingo com sequência", ("Duolingo", True)),
        ("Duolingo com sequencia 21h", ("Duolingo 21h", True)),
        ("AWS sequência 21h", ("AWS 21h", True)),
        ("Duolingo, sem sequência", ("Duolingo", False)),
        ("com sequência", ("", True)),
        ("Duolingo", ("Duolingo", None)),
        ("treinar sequência de flexões", ("treinar sequência de flexões", None)),
    ],
)
def test_extrair_sequencia(texto, esperado):
    assert datas.extrair_sequencia(texto) == esperado
