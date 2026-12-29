"""Decide o que avisar em cada hora. Não sabe nada de Telegram nem de AWS."""

from datetime import datetime

from rotina.datas import FUSO, data_local
from rotina.servico import Lista, Rotina

PRIMEIRO_AVISO = 8
HORAS_DAS_TAREFAS = frozenset({8, 11, 14, 17, 20, 23})
HORAS_DOS_HABITOS = frozenset({8, 10, 12, 14, 16, 18, 19, 20, 21, 22, 23})


def montar_aviso(rotina: Rotina, agora: datetime) -> Lista | None:
    """Devolve o que falta fazer e deve ser avisado nesta hora, ou None."""
    hora, hoje = agora.astimezone(FUSO).hour, data_local(agora)
    pendentes = rotina.pendentes(agora)
    # Depois da virada, o hábito já é o de amanhã: só volta a avisar às 8h.
    habitos = [situacao for situacao in pendentes.habitos if situacao.dia <= hoje]
    aviso = Lista(
        habitos if hora in HORAS_DOS_HABITOS else [],
        pendentes.tarefas if hora in HORAS_DAS_TAREFAS else [],
    )
    return aviso if aviso.habitos or aviso.tarefas else None
