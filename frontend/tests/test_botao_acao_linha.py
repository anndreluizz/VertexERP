"""Botao de acao de linha: componente unico, alvo de clique de 34px."""
from unittest import mock

from design import tokens
from design.widgets import LADO_BOTAO_LINHA, botao_acao_linha


def test_botao_acao_linha_tem_alvo_grande_e_dispara_a_acao(_qapp):
    acao = mock.Mock()
    bt = botao_acao_linha("edit-2", tokens.PRIMARIA, tokens.PRIMARIA_CLARA, "Editar produto", acao)
    assert bt.width() == bt.height() == LADO_BOTAO_LINHA >= 34
    assert bt.toolTip() == bt.accessibleName() == "Editar produto"
    bt.click()
    acao.assert_called_once_with()
