"""Testes do cabecalho da tela de PDV (Frente de Caixa) -- por
enquanto so' a logo da loja, que so' aparece quando a loja tem logo
cadastrado (mesmo padrao de telas/configuracoes.py)."""
import base64
from unittest import mock

from telas.pdv import PDV

# PNG 1x1 transparente valido -- o menor arquivo real que da pra
# decodificar de verdade (bytes fake tipo b"abc" nao geram pixmap).
_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8A"
    "AQUBAScY42YAAAAASUVORK5CYII="
)


def _tela_pdv(tem_logo=False, logo_bytes=_PNG_1X1):
    config = {"nome_loja": "Loja Teste", "tem_logo": tem_logo}
    with mock.patch("telas.pdv.layout.configuracoes", return_value=config):
        with mock.patch("telas.pdv.pdv.me", return_value={"id": 1}):
            with mock.patch(
                "services.preferencias_service.carregar", return_value={}
            ):
                with mock.patch(
                    "telas.pdv.layout.comprovante_service.obter_logo_loja",
                    return_value=logo_bytes,
                ):
                    return PDV()


def test_logo_fica_escondida_quando_loja_nao_tem_logo_cadastrado():
    # isHidden() reflete o setVisible() explicito no codigo, sem
    # depender da janela-mae estar de fato na tela (isVisible() daria
    # sempre False aqui, ja que o teste nunca chama .show()).
    tela = _tela_pdv(tem_logo=False)
    assert tela.lbl_logo_pdv.isHidden() is True


def test_logo_aparece_no_cabecalho_quando_loja_tem_logo():
    tela = _tela_pdv(tem_logo=True)
    assert tela.lbl_logo_pdv.isHidden() is False
    assert not tela.lbl_logo_pdv.pixmap().isNull()


def test_logo_fica_escondida_se_loja_marca_tem_logo_mas_backend_nao_devolve_bytes():
    tela = _tela_pdv(tem_logo=True, logo_bytes=None)
    assert tela.lbl_logo_pdv.isHidden() is True


def test_montar_documento_orcamento_usa_template_premium_compartilhado():
    """Ver Fase 6 Onda 5 -- o orcamento passou a usar o mesmo
    cabecalho/tabela/total de utils/documento_html.py (antes tinha
    HTML proprio, inclusive com o bug de font-size em px que sai
    minusculo no PDF de verdade, ver docstring de
    utils/documento_html.py)."""

    tela = _tela_pdv(tem_logo=False)
    tela.itens = [
        {"id": 1, "codigo": "P1", "nome": "Camiseta", "preco": 50.0,
         "quantidade": 2, "estoque": 10},
    ]

    with mock.patch(
        "telas.pdv.orcamento.configuracoes",
        return_value={"nome_loja": "Loja Teste"},
    ), mock.patch(
        "telas.pdv.orcamento.comprovante_service.obter_logo_loja", return_value=None,
    ):
        documento = tela._montar_documento_orcamento()

    # toHtml() re-serializa via o motor do proprio QTextDocument (nao
    # e' o HTML original) -- serve pra confirmar que o conteudo entrou
    # certo, nao pra inspecionar o CSS de origem (ver
    # test_documento_html.py pra checar ausencia de font-size em px
    # direto no HTML gerado pelos helpers compartilhados)
    html = documento.toHtml()

    assert "ORÇAMENTO" in html
    assert "Camiseta" in html
    assert "R$ 100,00" in html  # total = 50 * 2


def test_separar_multiplicador_quantidade_antes_do_asterisco():
    from telas.pdv import _separar_multiplicador

    assert _separar_multiplicador("3*7891234580450") == (3, "7891234580450")
    assert _separar_multiplicador("12 * 98") == (12, "98")
    assert _separar_multiplicador("3*") == (3, "")


def test_separar_multiplicador_sem_asterisco_ou_invalido_e_codigo_normal():
    from telas.pdv import _separar_multiplicador

    assert _separar_multiplicador("7891234580450") == (1, "7891234580450")
    # nao-numero ou zero antes do "*" -> faz parte do codigo/nome
    assert _separar_multiplicador("BOLSA*G") == (1, "BOLSA*G")
    assert _separar_multiplicador("0*98") == (1, "0*98")


def test_cartao_do_cliente_mostra_situacao_do_fiado():
    tela = _tela_pdv()
    assert tela.lbl_cliente.text() == "Balcão (sem cliente)"
    cliente = {"id": 7, "nome": "Maria do Socorro", "limite_credito": 500,
               "_agr": {"saldo_devedor": 154.0, "dias_em_atraso": 5}}
    tela.definir_cliente(cliente)
    assert tela.lbl_cliente.text() == "Maria do Socorro"
    assert tela.lbl_cliente_info.text() == "Fiado em aberto · deve R$ 154,00 de R$ 500,00"
    assert tela.bt_selecionar_cliente.text() == "Trocar  F2"
    tela.limpar_cliente()
    assert tela.lbl_cliente_info.text() == "Para fiado, escolha um cliente"


def test_dica_do_campo_de_busca_tem_cor_propria():
    """A dica do campo do PDV sumia em alguns temas: cor fixa no stylesheet."""
    import inspect
    from telas.pdv import layout
    assert "placeholder-text-color" in inspect.getsource(layout)


def test_botoes_de_pagamento_ocupam_a_grade_sem_buraco():
    """3 na primeira linha, o resto dividindo a segunda inteira."""
    from telas.pagamento import FORMAS
    tela = _tela_pdv()
    from PySide6.QtWidgets import QGridLayout
    cartao = tela.botoes_forma_pdv[FORMAS[0][1]].parentWidget()
    grade = cartao.findChild(QGridLayout)
    ocupadas = set()
    for i in range(grade.count()):
        linha, coluna, _, largura = grade.getItemPosition(i)
        if grade.itemAt(i).widget() in tela.botoes_forma_pdv.values():
            ocupadas |= {(linha, c) for c in range(coluna, coluna + largura)}
    assert ocupadas == {(l, c) for l in (0, 1) for c in range(6)}


def test_bloco_de_desconto_rola_e_finalizar_fica_fixo():
    """Em janela baixa a coluna da direita rola (nada e' espremido) e o
    botao Finalizar fica fora da area rolavel, sempre visivel.
    (Sem show(): mostrar o PDV inteiro derrubava o Qt offscreen no CI.)"""
    from PySide6.QtWidgets import QScrollArea
    tela = _tela_pdv()
    rolagem = next(r for r in tela.findChildren(QScrollArea) if r.isAncestorOf(tela.bloco_ajuste))
    assert rolagem.isAncestorOf(tela.bloco_ajuste)
    assert not rolagem.isAncestorOf(tela.bt_pagar)
    assert not rolagem.isAncestorOf(tela.bt_cancelar)


def test_logo_do_pdv_e_grande_e_com_cantos_arredondados():
    from telas.pdv.layout import LADO_LOGO_PDV
    tela = _tela_pdv(tem_logo=True)
    assert tela.lbl_logo_pdv.width() == LADO_LOGO_PDV >= 64
    img = tela.lbl_logo_pdv.pixmap().toImage()
    # canto recortado (transparente) e centro preenchido
    assert img.pixelColor(0, 0).alpha() == 0
    assert img.pixelColor(img.width() // 2, img.height() // 2).alpha() == 255


def test_alt_numero_abre_o_pagamento_na_forma_certa():
    from unittest import mock
    from telas.pagamento import FORMAS
    tela = _tela_pdv()
    assert [a.key().toString() for a in tela.atalhos_forma] == [f"Alt+{i + 1}" for i in range(len(FORMAS))]
    with mock.patch.object(tela, "finalizar_venda") as fin:
        tela.atalhos_forma[1].activated.emit()
    fin.assert_called_once_with(FORMAS[1][1])
    assert "Alt+2" in tela.botoes_forma_pdv[FORMAS[1][1]].toolTip()
