"""Termos de uso e Politica de privacidade. O texto mora em assets/textos e e'
o mesmo publicado no site: mudou aqui, gerar o site de novo."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from design import tokens
from design.paths import caminho_asset
from design.widgets import BotaoPrimario, DialogoPadrao

TITULOS = {"termos": "Termos de uso", "privacidade": "Política de privacidade"}


def rotulo_com_links(antes, parent, alinhar=Qt.AlignCenter):
    """Frase pequena com os dois links; clicar abre o texto em cima de `parent`."""
    estilo = f"color:{tokens.PRIMARIA}; font-weight:600; text-decoration:none"
    lbl = QLabel(
        f"{antes}<a href='termos' style='{estilo}'>Termos de uso</a> e a "
        f"<a href='privacidade' style='{estilo}'>Política de privacidade</a>"
    )
    lbl.setWordWrap(True)
    lbl.setAlignment(alinhar)
    lbl.setStyleSheet(
        f"background:transparent; border:none; color:{tokens.TEXTO_SECUNDARIO}; font-size:{tokens.TAMANHO_SM}px;"
    )
    lbl.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
    lbl.linkActivated.connect(lambda qual: DialogoTermos(qual, parent).exec())
    return lbl


class DialogoTermos(DialogoPadrao):

    def __init__(self, qual, parent=None):
        super().__init__(TITULOS[qual], "Vertex ERP", "file-text", largura=DialogoPadrao.MEDIO, parent=parent)
        with open(caminho_asset("textos", f"{qual}.html"), encoding="utf-8") as arquivo:
            html = arquivo.read()
        self.texto = QLabel(html.replace("<h2>", f"<h3 style='color:{tokens.TEXTO}'>").replace("</h2>", "</h3>"))
        self.texto.setTextFormat(Qt.RichText)
        self.texto.setWordWrap(True)
        self.texto.setAlignment(Qt.AlignTop)
        self.texto.setStyleSheet(
            f"background:transparent; border:none; color:{tokens.TEXTO_SECUNDARIO}; font-size:{tokens.TAMANHO_MD}px;"
        )
        self.corpo.addWidget(self.texto)
        bt = BotaoPrimario("Entendi")
        bt.clicked.connect(self.accept)
        self.definir_botoes(bt)
        self.bt_cancelar.hide()
        self.ajustar_altura()
