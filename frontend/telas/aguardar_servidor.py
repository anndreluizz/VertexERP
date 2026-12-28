from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

from design import tokens
from design.icons import icone_pixmap
from design.responsive import tamanho_fixo_seguro
from design.widgets import BotaoSecundario
from services import api
from services.worker import rodar_em_thread

_INTERVALO_MS = 2000
_DEMORANDO_MS = 3 * 60 * 1000


class AguardarServidorDialog(QDialog):
    """No PC-servidor, espera o próprio backend responder em vez de pedir
    um IP (PC lento demora a ligar o banco). Fecha sozinha quando conecta;
    `existe` guarda a resposta de existe_usuario()."""

    def __init__(self, parent=None):

        super().__init__(parent)

        self.existe = None

        self.setWindowTitle("Vertex ERP")
        tamanho_fixo_seguro(self, 400, 300)
        self.setStyleSheet(f"background:{tokens.CARD};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 24)
        layout.setSpacing(8)

        icone = QLabel()
        icone.setFixedSize(56, 56)
        icone.setAlignment(Qt.AlignCenter)
        icone.setStyleSheet(f"""
            background:{tokens.PRIMARIA_CLARA}; border-radius:28px;
        """)
        icone.setPixmap(icone_pixmap("store", cor=tokens.PRIMARIA, tamanho=24))

        titulo = QLabel("Ligando o sistema...")
        titulo.setAlignment(Qt.AlignCenter)
        titulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_LG}px;
            font-weight:600; color:{tokens.TEXTO};
        """)

        self.lbl_texto = QLabel(
            "Pode demorar alguns minutos em computadores mais lentos. "
            "Esta janela fecha sozinha quando estiver pronto."
        )
        self.lbl_texto.setWordWrap(True)
        self.lbl_texto.setAlignment(Qt.AlignCenter)
        self.lbl_texto.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)

        bt_fechar = BotaoSecundario("Fechar")
        bt_fechar.setMinimumHeight(40)
        bt_fechar.clicked.connect(self.reject)

        layout.addWidget(icone, alignment=Qt.AlignHCenter)
        layout.addSpacing(6)
        layout.addWidget(titulo)
        layout.addWidget(self.lbl_texto)
        layout.addStretch()
        layout.addWidget(bt_fechar)

        self._proxima = QTimer(self)
        self._proxima.setSingleShot(True)
        self._proxima.timeout.connect(self._tentar)
        self._proxima.start(0)

        self._demora = QTimer(self)
        self._demora.setSingleShot(True)
        self._demora.timeout.connect(self._avisar_demora)
        self._demora.start(_DEMORANDO_MS)

    def _tentar(self):
        rodar_em_thread(
            self,
            api.existe_usuario,
            ao_sucesso=self._ao_conectar,
            ao_erro=self._ao_falhar,
        )

    def _ao_conectar(self, existe):
        self.existe = existe
        self.accept()

    def _ao_falhar(self, _erro):
        self._proxima.start(_INTERVALO_MS)

    def _avisar_demora(self):
        self.lbl_texto.setText(
            "Está demorando mais que o normal. Você pode continuar "
            "esperando ou reiniciar o computador e abrir o Vertex de novo."
        )
