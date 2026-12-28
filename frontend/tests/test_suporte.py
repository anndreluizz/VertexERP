"""Janela de ajuda e suporte: perguntas, busca e contato."""
from unittest import mock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QWidget

from telas import suporte
from telas.suporte import BolinhaSuporte, DialogoSuporte, PainelSuporte


def _visiveis(janela):
    return [i.botao.text() for i in janela.itens if not i.isHidden()]


def test_clicar_abre_uma_resposta_por_vez():
    janela = DialogoSuporte()
    a, b = janela.itens[:2]
    assert a.lbl_resposta.isHidden()
    a.botao.click()
    assert not a.lbl_resposta.isHidden()
    b.botao.click()
    assert a.lbl_resposta.isHidden() and not b.lbl_resposta.isHidden()
    b.botao.click()
    assert b.lbl_resposta.isHidden()


def test_busca_sem_acento_e_sem_resultado():
    janela = DialogoSuporte()
    janela.campo.setText("DEVOLUCAO")
    assert _visiveis(janela) == ["Como faço troca ou devolução?"]
    assert janela.grupos["Produtos"][0].isHidden() and janela.lbl_vazio.isHidden()
    janela.campo.setText("xyzxyz")
    assert _visiveis(janela) == [] and not janela.lbl_vazio.isHidden()
    janela.campo.clear()
    assert len(_visiveis(janela)) == len(suporte.PERGUNTAS)


def test_assinatura_so_aparece_quando_tem_cobranca():
    assert "Assinatura" not in DialogoSuporte().grupos
    assert "Assinatura" in DialogoSuporte(cobranca=True).grupos


def test_login_ja_abre_na_resposta_da_senha():
    janela = DialogoSuporte(busca="esqueci senha")
    assert _visiveis(janela) == ["Esqueci minha senha. E agora?"]
    assert not next(i for i in janela.itens if not i.isHidden()).lbl_resposta.isHidden()


@pytest.mark.parametrize("numero", ["", "5511900000000"])
def test_contato_so_com_numero_configurado(numero):
    with mock.patch.object(suporte, "WHATSAPP", numero), \
         mock.patch.object(suporte.QDesktopServices, "openUrl") as abrir:
        janela = DialogoSuporte("Loja Exemplo", "abc-1")
        assert janela.bt_whatsapp.isHidden() is (not numero)
        if numero:
            janela.bt_whatsapp.click()
            url = unquote(abrir.call_args[0][0].toString())
            assert url.startswith("https://wa.me/5511900000000?text=")
            assert "Loja: Loja Exemplo" in url and "Código da loja: abc-1" in url


def test_codigo_da_loja_explica_e_copia():
    assert DialogoSuporte().bt_codigo is None
    janela = DialogoSuporte("Loja Exemplo", "abc-1")
    janela.bt_codigo.click()
    assert QGuiApplication.clipboard().text() == "abc-1"
    assert janela.bt_codigo.text() == "Código copiado"


def test_bolinha_fica_no_canto_e_abre_com_um_clique():
    janela = QWidget()
    janela.resize(800, 600)
    bolinha, cliques = BolinhaSuporte(janela), []
    bolinha.clicada.connect(lambda: cliques.append(1))
    janela.show()
    assert (bolinha.geometry().right(), bolinha.geometry().bottom()) == (787, 587)
    janela.resize(1000, 700)
    assert (bolinha.geometry().right(), bolinha.geometry().bottom()) == (987, 687)
    QTest.mouseClick(bolinha, Qt.LeftButton)
    assert cliques == [1]
    assert bolinha.focusPolicy() == Qt.NoFocus


def test_bolinha_arrastada_guarda_o_lugar_e_nao_abre():
    janela = QWidget()
    janela.resize(800, 600)
    bolinha, cliques, lugares = BolinhaSuporte(janela), [], []
    bolinha.clicada.connect(lambda: cliques.append(1))
    bolinha.movida.connect(lugares.append)
    janela.show()
    antes = bolinha.pos()
    QTest.mousePress(bolinha, Qt.LeftButton, pos=QPoint(20, 20))
    QTest.mouseMove(bolinha, QPoint(20, -180))
    QTest.mouseRelease(bolinha, Qt.LeftButton, pos=QPoint(20, 20))
    assert cliques == [] and bolinha.pos() == antes - QPoint(0, 200)
    assert lugares == [[12, 212]]
    assert BolinhaSuporte(janela, lugares[0]).pos() == bolinha.pos()


@pytest.mark.parametrize("canto", [None, "x", [1], [99999, 99999]])
def test_bolinha_com_lugar_invalido_continua_na_janela(canto):
    janela = QWidget()
    janela.resize(800, 600)
    assert janela.rect().contains(BolinhaSuporte(janela, canto).geometry())


def test_telinha_abre_no_canto_acompanha_e_nao_sai_da_janela():
    janela = QWidget()
    janela.resize(1180, 624)
    bolinha = BolinhaSuporte(janela)
    painel = PainelSuporte(bolinha)
    janela.show()
    painel.show()
    assert not painel.isWindow()
    assert painel.geometry().right() == bolinha.geometry().right()
    assert painel.geometry().bottom() < bolinha.geometry().top()
    janela.resize(1500, 900)
    assert painel.geometry().right() == bolinha.geometry().right()
    for x, y in ((0, 0), (1448, 0), (0, 848), (700, 400)):  # arrastada pra qualquer lado
        bolinha.move(x, y)
        assert janela.rect().contains(painel.geometry())
        assert not painel.geometry().intersects(bolinha.geometry())


def test_esc_fecha_so_a_telinha_e_devolve_o_cursor():
    janela, vendas = QWidget(), []
    janela.resize(1180, 624)
    campo = QLineEdit(janela)
    QShortcut(QKeySequence("Esc"), janela).activated.connect(lambda: vendas.append("cancelou"))
    bolinha = BolinhaSuporte(janela)
    janela.show()
    janela.activateWindow()
    campo.setFocus()
    painel = PainelSuporte(bolinha)
    painel.show()
    painel.campo.setFocus()
    QTest.keyClick(painel.campo, Qt.Key_Escape)
    assert painel.isHidden() and vendas == []
    assert janela.focusWidget() is campo
