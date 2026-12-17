"""Mensagem de erro que diz o que fazer, nao o texto cru da excecao.

Motivo dado pelo servidor ("Conta ja foi paga.") ja explica e passa direto;
falha de rede e erro tecnico viram uma orientacao."""

import requests

_DICA = " Tente de novo; se continuar, feche e abra o app ou avise o suporte."
_REDE = (
    "Sem conexão com o servidor. Confira a rede (Wi-Fi/cabo) e se o "
    "computador da loja está ligado, depois tente de novo."
)
_TECNICO = (
    "HTTPSConnectionPool", "HTTPConnectionPool", "Traceback", "object has no attribute",
    "NoneType", "KeyError", "JSONDecodeError", "Max retries", "<class", "0x",
)


def mensagem_de_erro(erro, fallback="Não foi possível concluir a operação."):
    if isinstance(erro, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
        return _REDE

    texto = str(erro).strip()
    if not texto or any(marca in texto for marca in _TECNICO):
        return fallback + _DICA
    return texto
