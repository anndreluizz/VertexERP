"""Produto em KG/L no PDV: peso digitado (janela ou "0,350*codigo"),
carrinho mostra "0,350 kg" e o subtotal arredonda no centavo."""
from unittest import mock

from PySide6.QtWidgets import QLabel

from telas.pdv import _separar_multiplicador
from test_pdv import _tela_pdv
from utils.formatacao import formatar_quantidade, subtotal_item

_PICANHA = {"id": 7, "codigo": "0007", "nome": "PICANHA", "preco": "39.90",
            "estoque": 12.5, "unidade": "KG"}
_CAMISETA = {"id": 8, "codigo": "0008", "nome": "CAMISETA", "preco": "50.00",
             "estoque": 10, "unidade": "UN"}


def test_multiplicador_aceita_peso_com_virgula():
    assert _separar_multiplicador("0,350*0007") == (0.35, "0007")
    assert _separar_multiplicador("1.5*0007") == (1.5, "0007")
    assert _separar_multiplicador("3*0007") == (3, "0007")


def test_formatar_quantidade_e_subtotal():
    assert formatar_quantidade(0.35, "KG") == "0,350 kg"
    assert formatar_quantidade(2, "UN") == "2"
    assert subtotal_item(39.90, 0.347) == 13.85  # 13,8453
    assert subtotal_item(1.00, 0.125) == 0.13  # meio pra cima, igual backend


def test_produto_por_kg_pede_peso_e_soma_no_carrinho():
    tela = _tela_pdv()
    with mock.patch("telas.pdv.pdv.pedir_peso", return_value=0.347):
        assert tela.adicionar_produto_ao_carrinho(_PICANHA, 1)
    assert tela.itens[0]["quantidade"] == 0.347
    # so' o widget desenha a quantidade (texto na celula duplicava por baixo do chip)
    assert tela.tabela.item(0, 3).text() == ""
    assert tela.tabela.cellWidget(0, 3).findChild(QLabel).text() == "0,347 kg"

    # "0,5*codigo" ja traz o peso: nao abre a janela
    with mock.patch("telas.pdv.pdv.pedir_peso") as janela:
        tela.adicionar_produto_ao_carrinho(_PICANHA, 0.5)
    janela.assert_not_called()
    assert tela.itens[0]["quantidade"] == 0.847


def test_cancelar_peso_nao_adiciona_e_un_recusa_virgula():
    tela = _tela_pdv()
    with mock.patch("telas.pdv.pdv.pedir_peso", return_value=None):
        assert not tela.adicionar_produto_ao_carrinho(_PICANHA, 1)
    assert not tela.adicionar_produto_ao_carrinho(_CAMISETA, 0.5)
    assert tela.itens == []


def test_peso_acima_do_estoque_e_recusado():
    tela = _tela_pdv()
    with mock.patch("telas.pdv.pdv.pedir_peso", return_value=13.0):
        assert not tela.adicionar_produto_ao_carrinho(_PICANHA, 1)


def test_janela_de_peso_devolve_valor_digitado():
    from PySide6.QtWidgets import QInputDialog
    from telas.pdv.comum import pedir_peso

    with mock.patch.object(QInputDialog, "exec", return_value=1), \
         mock.patch.object(QInputDialog, "doubleValue", return_value=0.3456):
        assert pedir_peso(None, _PICANHA) == 0.346
    with mock.patch.object(QInputDialog, "exec", return_value=0):
        assert pedir_peso(None, _PICANHA) is None


def test_cupom_mostra_peso_e_preco_do_quilo():
    from services import impressora_termica_service as svc

    dados = {
        "venda_id": 1, "data": "2026-11-07T10:00:00", "usuario_nome": "Ana",
        "itens": [
            {"nome": "Carne moida", "quantidade": 0.347, "unidade": "KG",
             "valor_unitario": 39.9, "subtotal": 13.85},
            {"nome": "Arroz", "quantidade": 2, "valor_unitario": 5.0, "subtotal": 10.0},
        ],
        "desconto": 0, "valor_total": 23.85, "forma_pagamento": "DINHEIRO",
    }
    cupom = svc.gerar_comandos_comprovante(dados, {"nome_loja": "Loja"})

    assert svc._codificar_texto("0,347 kg x R$ 39,90") in cupom
    # o peso conta como 1 unidade, nao 0,347
    assert svc._codificar_texto("2 itens · 3 unidades") in cupom


def test_busca_de_produto_aceita_peso_antes_do_asterisco():
    from telas.buscar_produto import BuscarProdutoDialog

    parse = BuscarProdutoDialog.parse_quantidade_termo
    assert parse(None, "0,350*carne") == (0.35, "carne")
    assert parse(None, "3*arroz") == (3, "arroz")
    assert parse(None, "arroz") == (1, "arroz")


def test_nome_no_campo_do_pdv_com_peso_entra_direto_se_achou_um():
    """"3,24*picanha": sem codigo, 1 produto com esse nome entra com o peso digitado."""
    tela = _tela_pdv()
    tela.campo_codigo.setText("3,24*picanha")
    with mock.patch("telas.pdv.pdv.buscar_produto", return_value=None),             mock.patch("telas.pdv.pdv.pesquisar_produtos", return_value=[_PICANHA]):
        tela.processar_codigo()
    assert tela.itens[0]["quantidade"] == 3.24
    assert tela.campo_codigo.text() == ""


def test_nome_com_varios_achados_abre_a_busca_ja_preenchida():
    tela = _tela_pdv()
    tela.campo_codigo.setText("3,24*carne")
    with mock.patch("telas.pdv.pdv.buscar_produto", return_value=None),             mock.patch("telas.pdv.pdv.pesquisar_produtos", return_value=[_PICANHA, _CAMISETA]),             mock.patch.object(type(tela), "_abrir_busca_com") as busca:
        tela.processar_codigo()
    busca.assert_called_once_with("3,24*carne")
    assert tela.itens == []


def test_busca_de_produto_nao_trunca_o_peso():
    """Signal(dict, int) transformava 0,35 em 0 quando o peso vinha da busca (F1)."""
    from telas.buscar_produto import BuscarProdutoDialog

    recebido = []
    with mock.patch("telas.buscar_produto.pesquisar_produtos", return_value=[]):
        dialog = BuscarProdutoDialog(None, "0,350*carne")
    dialog.produto_selecionado.connect(lambda produto, qtd: recebido.append(qtd))
    dialog.produto_selecionado.emit(_PICANHA, 0.35)
    assert recebido == [0.35]
    assert dialog.busca.text() == "0,350*carne"
