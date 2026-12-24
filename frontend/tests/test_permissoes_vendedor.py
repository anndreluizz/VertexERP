"""As telas avisam antes o que o backend recusa ao Vendedor."""
from unittest import mock

import pytest

from services import api
from telas.cadastro_cliente import CadastroClienteDialog
from telas.ficha_cliente import LancarFiadoDialog
from tests.test_pdv import _tela_pdv

VENDEDOR = {"admin": False, "permissoes": []}
ADMIN = {"admin": True}
_CLIENTE = {"id": 3, "nome": "MARIA", "ativo": True, "limite_credito": 200.0}


@pytest.mark.parametrize("info, desconto, abre", [
    (VENDEDOR, "10,00", True), (VENDEDOR, "10,01", False), (ADMIN, "50,00", True),
])
def test_pdv_barra_desconto_antes_do_pagamento(_qapp, monkeypatch, info, desconto, abre):
    tela = _tela_pdv()
    monkeypatch.setattr(api, "_INFO_USUARIO_CACHE", info)
    tela.itens = [{"id": 1, "codigo": "P1", "nome": "Camiseta", "preco": 50.0, "quantidade": 2, "estoque": 9}]
    tela.campo_desconto.setText(desconto)

    with mock.patch("telas.pdv.pdv.PagamentoWindow") as pagamento, mock.patch(
        "telas.pdv.pdv.QMessageBox.warning"
    ) as aviso:
        pagamento.return_value.exec.return_value = 0  # fecha sem pagar
        tela.finalizar_venda()

    assert pagamento.called is abre
    assert aviso.called is not abre


@pytest.mark.parametrize("info, livre", [(VENDEDOR, False), (ADMIN, True)])
def test_cadastro_trava_situacao_e_limite(_qapp, monkeypatch, info, livre):
    monkeypatch.setattr(api, "_INFO_USUARIO_CACHE", info)
    tela = CadastroClienteDialog(cliente=_CLIENTE)

    assert tela.chk_ativo.isEnabled() is livre
    assert tela.limite_credito.isEnabled() is livre


@pytest.mark.parametrize("info, aparece", [(VENDEDOR, False), (ADMIN, True)])
def test_divida_anterior_so_pra_quem_corrige_fiado(_qapp, monkeypatch, info, aparece):
    monkeypatch.setattr(api, "_INFO_USUARIO_CACHE", info)
    tela = LancarFiadoDialog(_CLIENTE, 0)

    assert tela.cartao_tipo_divida.isHidden() is not aparece
