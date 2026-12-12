"""422 de validacao (detail = lista) nao pode chegar na tela de login como lista."""
from unittest import mock

from services import api


def _resposta(status, corpo):
    r = mock.Mock()
    r.status_code = status
    r.json.return_value = corpo
    return r


def test_detail_em_lista_vira_mensagem_generica():
    corpo = {"detail": [{"type": "value_error", "msg": "e-mail invalido"}]}
    with mock.patch.object(api, "_requisitar", return_value=_resposta(422, corpo)):
        ok, mensagem, _ = api.login("a@b.com", "x")
    assert ok is False
    assert isinstance(mensagem, str) and mensagem


def test_detail_em_texto_continua_igual():
    with mock.patch.object(api, "_requisitar", return_value=_resposta(401, {"detail": "Senha errada"})):
        _, mensagem, _ = api.login("a@b.com", "x")
    assert mensagem == "Senha errada"
