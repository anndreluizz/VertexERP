"""ExecEmPainel: o dialogo abre como painel por cima da janela principal e
devolve o mesmo resultado de exec(); sem janela principal usa o exec normal."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow

from design.painel_lateral import ExecEmPainel


class _Dlg(ExecEmPainel, QDialog):
    pass


def test_sem_janela_principal_usa_exec_normal():
    d = _Dlg()
    chamado = []
    QTimer.singleShot(0, lambda: (chamado.append(True), d.accept()))
    assert d.exec() == QDialog.Accepted
    assert chamado


def test_com_janela_principal_vira_painel_e_devolve_resultado(monkeypatch):
    app = QApplication.instance()
    j = QMainWindow()
    j.resize(900, 600)
    j.show()
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: j))
    d = _Dlg()
    visto = {}

    def olhar():
        visto["filho"] = d.parent() is j
        visto["na_direita"] = d.geometry().right() >= j.width() - 2
        d.accept()

    QTimer.singleShot(400, olhar)
    assert d.exec() == QDialog.Accepted
    assert visto == {"filho": True, "na_direita": True}
    assert d.parent() is None       # volta a ser janela solta
    j.close()
