"""Novo Produto: bipar um codigo que ja' existe oferece somar ao
estoque em vez de deixar cadastrar de novo."""
from unittest import mock

from PySide6.QtWidgets import QDialog

from telas.cadastro_produto import busca_externa
from tests.test_cadastro_produto_enter import _tela

PRODUTO = {"id": 7, "codigo": "0007", "nome": "BOLSA", "estoque": 3}


def test_codigo_ja_cadastrado_vira_entrada_de_estoque(_qapp, monkeypatch):
    with mock.patch.object(busca_externa, "buscar_produto", return_value=PRODUTO):
        assert busca_externa._buscar_produto_externo_com_flag("789", True, True) == (PRODUTO, None, True)

    tela = _tela(monkeypatch)
    tela.codigo_barras.setText("789")
    resposta = mock.Mock(status_code=201)
    with mock.patch.object(busca_externa.api, "usuario_tem_permissao", return_value=True), \
         mock.patch.object(busca_externa, "EntradaEstoqueDialog") as dialogo, \
         mock.patch.object(busca_externa, "ajustar_estoque", return_value=resposta) as ajustar:
        dialogo.return_value.exec.return_value = True
        dialogo.return_value.quantidade = 5
        tela._ao_buscar_automatico_sucesso((PRODUTO, None, True))

    assert ajustar.call_args[0][0]["produto_id"] == 7
    assert ajustar.call_args[0][0]["quantidade"] == 5
    assert ajustar.call_args[0][0]["tipo"] == "ENTRADA"
    assert tela.codigo_barras.text() == ""
    tela.close()


def _dialogo(**produto):
    from telas.cadastro_produto.entrada_estoque import EntradaEstoqueDialog
    return EntradaEstoqueDialog({**PRODUTO, "codigo_barras": "789", "preco": 10.0, **produto}, "789")


def test_bipar_de_novo_soma_um_e_enter_vazio_confirma(_qapp):
    d = _dialogo()
    for _ in range(2):
        d.campo.setText("789")
        d.campo.returnPressed.emit()
    assert d.quantidade == 3
    assert "estoque 6" in d.lbl_quantidade.text()  # 3 atual + 3
    d.campo.returnPressed.emit()  # Enter vazio
    assert d.result() == QDialog.Accepted and d.quantidade == 3


def test_digitar_numero_confirma_com_ele_e_lixo_e_ignorado(_qapp):
    d = _dialogo()
    d.campo.setText("abc")
    d.campo.returnPressed.emit()
    assert d.quantidade == 1 and d.result() != QDialog.Accepted
    d.campo.setText("12")
    d.campo.returnPressed.emit()
    assert d.quantidade == 12 and d.result() == QDialog.Accepted
