"""Toast: aviso curto some sozinho; texto longo continua dialogo."""
from unittest import mock

from PySide6.QtWidgets import QLabel, QMessageBox, QWidget

from widgets import toast as modulo


import pytest


@pytest.fixture(autouse=True)
def _limpa_janelas():
    """Fecha as janelas dos testes e esvazia o registro de toasts: toast
    vivo com a janela destruida pelo GC derrubava testes seguintes."""
    criadas = []
    global _janela
    original = _janela

    def _com_registro():
        w = original()
        criadas.append(w)
        return w

    _janela = _com_registro
    yield
    _janela = original
    from PySide6.QtCore import QCoreApplication, QEvent

    import shiboken6

    # destroi so' as janelas deste teste, na hora. Esvaziar a fila global
    # (sendPostedEvents/processEvents) destruia junto o que outros testes
    # deixaram pendente e o Qt abortava no meio disso.
    modulo._ativo.clear()
    for w in criadas:
        for t in w.findChildren(QWidget):
            t.hide()
        w.close()
        if shiboken6.isValid(w):
            shiboken6.delete(w)


def _janela():
    w = QWidget()
    w.resize(800, 600)
    w.show()
    return w


def test_aviso_curto_vira_toast_e_nao_abre_dialogo():
    janela = _janela()
    with mock.patch.object(QMessageBox, "information") as dialogo:
        modulo.informar(janela, "Titulo", "Salvo.")
    assert not dialogo.called
    assert any(l.text() == "Salvo." for l in janela.findChildren(QLabel))


def test_texto_longo_ou_com_quebra_continua_dialogo():
    janela = _janela()
    with mock.patch.object(QMessageBox, "information") as dialogo:
        modulo.informar(janela, "T", "linha 1\nlinha 2")
        modulo.informar(janela, "T", "x" * 200)
    assert dialogo.call_count == 2


def test_novo_toast_troca_o_anterior():
    janela = _janela()
    primeiro = modulo.toast(janela, "um")
    segundo = modulo.toast(janela, "dois")
    assert segundo is not primeiro
    assert modulo._ativo[janela] is segundo


def test_desfazer_cancela_a_acao_e_sem_desfazer_executa(qtbot=None):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QPushButton
    import time

    janela = _janela()
    feitas = []
    modulo.executar_com_desfazer(janela, "Vai apagar", lambda: feitas.append("a"), segundos=0)
    # segundos=0: dispara no proximo ciclo de eventos sem ninguem desfazer
    fim = time.time() + 1
    while not feitas and time.time() < fim:
        QCoreApplication.processEvents()
    assert feitas == ["a"]

    desfeitas = []
    modulo.executar_com_desfazer(janela, "Vai apagar", lambda: desfeitas.append("b"), segundos=1)
    botao = [b for b in janela.findChildren(QPushButton) if b.text() == "Desfazer"][-1]
    botao.click()
    fim = time.time() + 1.6
    while time.time() < fim:
        QCoreApplication.processEvents()
    assert desfeitas == []
