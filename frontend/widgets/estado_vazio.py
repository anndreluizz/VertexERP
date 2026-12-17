"""Lista vazia que diz o que fazer a seguir, com um botao -- nunca so'
"Nenhum item". Troca direta do QLabel `lbl_vazio`: mesmo setText/show/hide.
`com_botao` so' vale pro estado "nada cadastrado ainda"; filtro sem
resultado mostra so' o texto."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from design import tokens
from design.widgets import BotaoPrimario


class EstadoVazio(QWidget):

    def __init__(self, texto="", rotulo_botao=None, ao_clicar=None, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 48, 24, 48)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignCenter)

        self.rotulo = QLabel(texto)
        self.rotulo.setAlignment(Qt.AlignCenter)
        self.rotulo.setWordWrap(True)
        self.rotulo.setStyleSheet(
            f"background:transparent; color:{tokens.TEXTO_TERCIARIO};"
            f"font-size:{tokens.TAMANHO_BASE}px;"
        )
        layout.addWidget(self.rotulo)

        self.botao = None
        if rotulo_botao and ao_clicar:
            self.botao = BotaoPrimario(rotulo_botao, icone_nome="plus")
            self.botao.clicked.connect(lambda *_: ao_clicar())
            layout.addWidget(self.botao, alignment=Qt.AlignCenter)

    def setText(self, texto, com_botao=True):
        self.rotulo.setText(texto)
        if self.botao is not None:
            self.botao.setVisible(com_botao)

    def text(self):
        return self.rotulo.text()

    # compat com o QLabel que isto substitui
    def setAlignment(self, *_):
        pass

    def setWordWrap(self, *_):
        pass
