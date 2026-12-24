"""Excluir pergunta entre apagar de vez e so' inativar."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtWidgets import QMessageBox

from services import api
from telas import produtos
from telas.ficha_cliente import ficha
from widgets.dialogs import message_dialog


@pytest.mark.parametrize("botao, esperado", [
    ("Excluir de vez", "definitivo"), ("Só inativar", "inativar"), ("Cancelar", None),
])
def test_pergunta_devolve_a_escolha_e_enter_cancela(_qapp, monkeypatch, botao, esperado):
    def clicar(caixa):
        assert caixa.defaultButton().text() == "Cancelar"
        next(b for b in caixa.buttons() if b.text() == botao).click()

    monkeypatch.setattr(QMessageBox, "exec", clicar)
    assert message_dialog.perguntar_exclusao(None, "t", "x") == esperado


@pytest.mark.parametrize("escolha, chamadas", [
    ("definitivo", [mock.call(7, definitivo=True)]),
    ("inativar", [mock.call(7, definitivo=False)]),
    (None, []),
])
def test_produto(_qapp, monkeypatch, escolha, chamadas):
    excluir = mock.Mock(return_value=SimpleNamespace(status_code=200))
    monkeypatch.setattr(produtos, "perguntar_exclusao", lambda *a, **k: escolha)
    monkeypatch.setattr(produtos, "excluir_produto", excluir)
    monkeypatch.setattr(produtos, "informar", mock.Mock())

    produtos.Produtos._excluir_um(mock.Mock(), {"id": 7, "nome": "BONE"})

    assert excluir.mock_calls == chamadas


@pytest.mark.parametrize("info, definitivo", [
    ({"admin": True}, True), ({"admin": False, "permissoes": []}, False),
])
def test_cliente_so_admin_exclui_de_vez(_qapp, monkeypatch, info, definitivo):
    monkeypatch.setattr(api, "_INFO_USUARIO_CACHE", info)
    monkeypatch.setattr(ficha, "perguntar_exclusao", lambda *a, **k: "definitivo")
    monkeypatch.setattr(ficha, "perguntar", lambda *a, **k: QMessageBox.Yes)
    rodar = mock.Mock()
    monkeypatch.setattr(ficha, "rodar_em_thread", rodar)

    ficha.FichaClienteDialog.excluir_cliente_atual(mock.Mock(cliente={"id": 3, "nome": "MARIA"}))

    assert rodar.call_args.kwargs["definitivo"] is definitivo
