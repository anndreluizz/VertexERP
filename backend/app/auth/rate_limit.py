"""Freio simples contra tentativa de senha por força bruta no login --
em memória mesmo (o backend roda num único processo, ver
backend_entry.py::uvicorn.run sem workers=), sem precisar de Redis
nem tabela nova no banco. Reinicia zerado se o servidor reiniciar --
tradeoff aceitável pra um sistema de loja de PC único/rede local, não
um serviço público exposto na internet."""

from collections import defaultdict
from datetime import datetime, timedelta

# poucas tentativas ruins de senha é normal (dedo trêmulo, teclado
# errado) -- 5 dentro de 15 minutos é generoso o bastante pra não
# irritar um caixa de verdade, mas já barra automação simples
MAX_TENTATIVAS = 5
JANELA = timedelta(minutes=15)
BLOQUEIO = timedelta(minutes=15)

# alem do par (ip + e-mail), cada IP tem um teto proprio MAIOR: sem ele,
# quem troca de e-mail a cada tentativa nunca seria barrado
MAX_TENTATIVAS_POR_IP = 30

# chave -> lista de timestamps das falhas recentes
_falhas: dict[str, list[datetime]] = defaultdict(list)

# chave -> até quando fica bloqueado
_bloqueados: dict[str, datetime] = {}


def _normalizar(email: str) -> str:
    return (email or "").strip().lower()


def _chaves(email: str, ip: str | None) -> list[str]:
    """Bloqueio por (ip + e-mail): quem erra a senha do admin de OUTRO
    computador nao trava o admin de verdade. Sem ip (None) cai no
    comportamento antigo, so por e-mail. Atras de proxy local (ex.:
    tailscale serve) todos chegam como 127.0.0.1, entao ai vale como antes."""
    chave = _normalizar(email)
    if not ip:
        return [chave]
    return [f"{ip}|{chave}", f"ip|{ip}"]


def _segundos_chave(chave: str) -> int:
    ate = _bloqueados.get(chave)
    if not ate:
        return 0
    restante = (ate - datetime.utcnow()).total_seconds()
    if restante <= 0:
        # o bloqueio já venceu -- limpa pra não ficar checando de novo
        _bloqueados.pop(chave, None)
        _falhas.pop(chave, None)
        return 0
    return int(restante) + 1


def segundos_ate_desbloquear(email: str, ip: str | None = None) -> int:
    """0 = não está bloqueado. Caso contrário, quantos segundos faltam."""
    return max(_segundos_chave(c) for c in _chaves(email, ip))


def registrar_falha(email: str, ip: str | None = None) -> None:
    agora = datetime.utcnow()
    for chave in _chaves(email, ip):
        # descarta falhas fora da janela antes de contar -- senão 5
        # tentativas erradas espalhadas ao longo de dias iam se acumular
        # pra sempre e bloquear alguém que só errou de vez em quando
        _falhas[chave] = [
            t for t in _falhas[chave] if agora - t < JANELA
        ] + [agora]

        teto = MAX_TENTATIVAS_POR_IP if chave.startswith("ip|") else MAX_TENTATIVAS
        if len(_falhas[chave]) >= teto:
            _bloqueados[chave] = agora + BLOQUEIO


def limpar(email: str, ip: str | None = None) -> None:
    """Chamado num login bem-sucedido -- zera o histórico de falhas do par
    (o teto por IP continua contando)."""
    chave = _chaves(email, ip)[0]
    _falhas.pop(chave, None)
    _bloqueados.pop(chave, None)
