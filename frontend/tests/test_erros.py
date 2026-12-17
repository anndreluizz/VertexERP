import requests

from utils.erros import mensagem_de_erro


def test_motivo_do_servidor_passa_direto():
    assert mensagem_de_erro(Exception("Conta já foi paga.")) == "Conta já foi paga."


def test_rede_vira_orientacao():
    msg = mensagem_de_erro(requests.exceptions.ConnectionError("HTTPSConnectionPool(host=..."))
    assert "Confira a rede" in msg and "HTTPSConnectionPool" not in msg


def test_texto_tecnico_ou_vazio_vira_fallback_com_dica():
    assert "Tente de novo" in mensagem_de_erro(KeyError("x'NoneType' object has no attribute 'a'"))
    assert "Tente de novo" in mensagem_de_erro(Exception(""), fallback="Não salvou.")
