"""Painel lateral: abre um QDialog como "drawer" que desliza da direita por cima
da janela principal, em vez de uma janela solta.

Uso: `class MeuDialogo(ExecEmPainel, QDialog)`. Quem chama continua com
`if tela.exec() != QDialog.Accepted`; o resultado e' o mesmo. Sem janela
principal ativa (testes, ou aberto de dentro de outro dialogo) cai no
comportamento antigo de janela modal.
"""
from PySide6.QtCore import QEasingCurve, QEvent, QEventLoop, QObject, QPoint, QPropertyAnimation, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QPushButton, QWidget

from design import tokens
from design.icons import icone
from utils.acessibilidade import movimento_reduzido

_LARGURA_MIN = 560
_FRACAO_MAX = 0.85
_FRACAO_MIN = 0.75  # o painel ocupa pelo menos 3/4 da janela


class _Cortina(QWidget):
    """Fundo escurecido atras do painel; clicar nele fecha o painel (quem tem
    alteracao pendente pergunta antes, via ProtegeAlteracoes.reject)."""

    def __init__(self, janela, ao_clicar=None):
        super().__init__(janela)
        self._ao_clicar = ao_clicar
        self.setToolTip("Clique aqui para fechar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("background: rgba(14, 26, 51, 0.38);")
        self.setCursor(Qt.PointingHandCursor if ao_clicar else Qt.ArrowCursor)
        # botao de fechar sempre visivel, ao lado do painel (nao depende do
        # que o formulario tem por dentro)
        self.bt_fechar = QPushButton(self)
        self.bt_fechar.setFixedSize(40, 40)
        self.bt_fechar.setIcon(icone("x", cor="#FFFFFF", tamanho=18))
        self.bt_fechar.setCursor(Qt.PointingHandCursor)
        self.bt_fechar.setToolTip("Fechar")
        self.bt_fechar.setAccessibleName("Fechar")
        self.bt_fechar.setFocusPolicy(Qt.NoFocus)
        self.bt_fechar.setStyleSheet(
            f"QPushButton {{ background:rgba(255,255,255,0.16); color:white; border:none;"
            f" border-radius:{tokens.RADIUS_MD}px; font-size:{tokens.TAMANHO_LG}px; }}"
            "QPushButton:hover { background:rgba(255,255,255,0.28); }"
        )
        if ao_clicar:
            self.bt_fechar.clicked.connect(ao_clicar)

    def mousePressEvent(self, evento):
        if self._ao_clicar:
            self._ao_clicar()


class _Acompanha(QObject):
    """Mantem cortina e painel certos quando a janela principal muda de tamanho."""

    def __init__(self, janela, cortina, painel, largura_de):
        super().__init__(janela)
        self._janela, self._cortina, self._painel, self._largura_de = janela, cortina, painel, largura_de
        janela.installEventFilter(self)

    def eventFilter(self, objeto, evento):
        if objeto is self._janela and evento.type() == QEvent.Resize:
            self.ajustar()
        return False

    def ajustar(self):
        j = self._janela
        self._cortina.setGeometry(0, 0, j.width(), j.height())
        largura = self._largura_de()
        self._painel.setGeometry(j.width() - largura, 0, largura, j.height())
        self._cortina.bt_fechar.move(max(8, j.width() - largura - 48), 16)


class ExecEmPainel:

    def exec(self):
        janela = QApplication.activeWindow()
        if not isinstance(janela, QMainWindow) or not janela.isVisible():
            return super().exec()

        cortina = _Cortina(janela, self.reject)
        # largura: o que o formulario pede, dentro de [560, 92% da janela]
        pedida = max(self.sizeHint().width(), self.minimumSizeHint().width(), self.minimumWidth(), self.width(), _LARGURA_MIN)

        def largura():
            return int(min(max(pedida, janela.width() * _FRACAO_MIN), janela.width() * _FRACAO_MAX))

        self.setParent(janela, Qt.Widget)
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        self.setAutoFillBackground(True)

        acompanha = _Acompanha(janela, cortina, self, largura)
        acompanha.ajustar()
        cortina.show()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

        if not movimento_reduzido():
            fim = self.pos()
            self.move(QPoint(janela.width(), 0))
            anim = QPropertyAnimation(self, b"pos", self)
            anim.setDuration(200)
            anim.setStartValue(QPoint(janela.width(), 0))
            anim.setEndValue(fim)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            self._anim_painel = anim
            anim.start()

        laco = QEventLoop()
        self.finished.connect(laco.quit)
        try:
            laco.exec()
        finally:
            try:
                self.finished.disconnect(laco.quit)
            except (RuntimeError, TypeError):
                pass
            janela.removeEventFilter(acompanha)
            acompanha.deleteLater()
            cortina.hide()
            cortina.deleteLater()
            # volta a ser janela solta, pra reabrir/reusar sem surpresa
            self.hide()
            self.setParent(None)
        return self.result()
