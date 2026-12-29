from datetime import datetime

from rotina.datas import FUSO


def em(dia, hora=12, minuto=0, mes=12, ano=2026):
    """Um momento em São Paulo. 28/12/2026 é uma segunda-feira."""
    return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO)
