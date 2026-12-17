from datetime import datetime, timedelta

from utils.formatacao import formatar_quando

AGORA = datetime(2026, 12, 17, 15, 0, 0)


def test_relativo_sem_segundos():
    assert formatar_quando(AGORA - timedelta(seconds=20), AGORA) == "agora"
    assert formatar_quando(AGORA - timedelta(minutes=5, seconds=40), AGORA) == "há 5 min"
    assert formatar_quando(AGORA - timedelta(hours=3), AGORA) == "há 3 h"
    assert formatar_quando(datetime(2026, 12, 16, 14, 30), AGORA) == "ontem 14:30"
    assert formatar_quando(datetime(2026, 12, 10, 9, 5), AGORA) == "10/12/2026 09:05"
