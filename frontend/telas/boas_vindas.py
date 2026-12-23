"""Boas-vindas e passo a passo do Vertex: uma cortina sobre a janela
principal que acende um item do menu por vez. Sempre da' pra pular; o
menu do perfil ("Como usar o Vertex") abre de novo."""
from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from design import tokens
from design.fonts import familia_titulo
from design.icons import icone_pixmap
from design.widgets import BotaoPrimario, BotaoSecundario

# (tela aberta e acesa no menu, icone, titulo, texto)
PASSOS = (
    ("produtos", "package", "Cadastre o que você vende",
     "Coloque nome, preço e quantidade. O estoque baixa sozinho a cada venda."),
    ("caixa", "wallet", "Abra o caixa do dia",
     "Diga quanto tem de troco na gaveta. No fim do dia, o Vertex mostra quanto deveria ter."),
    ("pdv", "shopping-cart", "Venda no PDV",
     "Leia o código de barras ou digite o nome, escolha a forma de pagamento e pronto. O atalho é F3."),
    ("clientes", "users", "Controle o fiado",
     "Veja quem deve, quanto e desde quando. Cada pagamento fica registrado na ficha do cliente."),
    ("relatorios", "bar-chart-2", "Acompanhe os resultados",
     "Vendas, lucro e produtos que mais saem, por dia ou por mês."),
)


class PassoAPasso(QWidget):
    """dias/ate: periodo gratis (None = so' o passo a passo, sem falar nele)."""

    terminou = Signal(str)  # tela pra abrir em seguida

    LARGURA = 440

    def __init__(self, janela, menu, passos, abrir_tela, dias=None, ate="", nome=""):
        super().__init__(janela)
        self._menu, self._abrir_tela = menu, abrir_tela
        self._passos = passos
        self._n = -1  # -1 = boas-vindas
        self._alvo = None
        self.setFocusPolicy(Qt.StrongFocus)

        self.cartao = QFrame(self)
        self.cartao.setObjectName("cartaoPasso")
        self.cartao.setFixedWidth(self.LARGURA)
        self.cartao.setStyleSheet(
            f"#cartaoPasso {{ background:{tokens.CARD}; border:none; border-radius:{tokens.RADIUS_LG}px; }}"
        )
        col = QVBoxLayout(self.cartao)
        col.setContentsMargins(28, 24, 28, 24)
        col.setSpacing(10)
        topo = QHBoxLayout()
        self.lbl_icone = QLabel()
        self.lbl_icone.setFixedSize(48, 48)
        self.lbl_icone.setAlignment(Qt.AlignCenter)
        self.lbl_icone.setStyleSheet(
            f"background:{tokens.PRIMARIA_CLARA}; border-radius:{tokens.RADIUS_MD}px;"
        )
        topo.addWidget(self.lbl_icone)
        topo.addStretch()
        self.lbl_etapa = self._texto(tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO, 600)
        topo.addWidget(self.lbl_etapa)
        col.addLayout(topo)
        self.lbl_titulo = self._texto(24, tokens.TEXTO, 700, f"font-family:'{familia_titulo()}';")
        self.lbl_texto = self._texto(tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        col.addWidget(self.lbl_titulo)
        col.addWidget(self.lbl_texto)
        col.addSpacing(8)
        botoes = QHBoxLayout()
        botoes.setSpacing(8)
        self.bt_sair = BotaoSecundario("Pular")
        self.bt_sair.clicked.connect(self.pular)
        self.bt_proximo = BotaoPrimario("Próximo")
        self.bt_proximo.clicked.connect(self.avancar)
        for bt in (self.bt_sair, self.bt_proximo):
            bt.setMinimumHeight(44)
        botoes.addWidget(self.bt_sair)
        botoes.addStretch()
        botoes.addWidget(self.bt_proximo)
        col.addLayout(botoes)

        ola = f"Bem-vindo ao Vertex, {nome}!" if nome else "Bem-vindo ao Vertex!"
        if dias:
            quanto = "1 dia grátis" if dias == 1 else f"{dias} dias grátis"
            texto = (f"Você tem {quanto}, com tudo liberado até {ate}. Não pedimos cartão: "
                     "você só assina se gostar.\n\nQuer ver como funciona? Leva 1 minuto.")
        else:
            texto = "Veja em 1 minuto como vender, controlar o estoque e cobrar o fiado."
        self._inicio = ("gift" if dias else "lightbulb", ola, texto)
        janela.installEventFilter(self)
        self._mostrar()

    def _texto(self, tamanho, cor, peso=400, extra=""):
        lbl = QLabel()
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"background:transparent; color:{cor}; font-size:{tamanho}px; font-weight:{peso};{extra}"
        )
        return lbl

    def abrir(self):
        self._ajustar()
        self.show()
        self.raise_()
        self.setFocus()

    def _mostrar(self):
        total = len(self._passos)
        if self._n < 0:
            nome_icone, titulo, texto = self._inicio
            self._alvo = None
            self.lbl_etapa.setText("")
            self.bt_sair.setText("Explorar sozinho")
            self.bt_proximo.setText("Ver como funciona")
        else:
            chave, nome_icone, titulo, texto = self._passos[self._n]
            self._abrir_tela(chave)
            self._alvo = self._menu.item(chave)
            ultimo = self._n == total - 1
            self.lbl_etapa.setText(f"{self._n + 1} de {total}")
            self.bt_sair.setText("Fechar" if ultimo else "Pular")
            self.bt_proximo.setText("Cadastrar meu primeiro produto" if ultimo else "Próximo")
        self.lbl_icone.setPixmap(icone_pixmap(nome_icone, cor=tokens.PRIMARIA, tamanho=24))
        self.lbl_titulo.setText(titulo)
        self.lbl_texto.setText(texto)
        self._ajustar()
        self.raise_()

    def _buraco(self):
        if self._alvo is None or not self._alvo.isVisible():
            return QRectF()
        canto = self._alvo.mapTo(self.parentWidget(), self._alvo.rect().topLeft())
        return QRectF(canto, self._alvo.size()).adjusted(-5, -5, 5, 5)

    def _ajustar(self):
        self.setGeometry(self.parentWidget().rect())
        self.cartao.layout().activate()
        # texto com quebra de linha: a altura depende da largura fixa do cartao
        self.cartao.setFixedHeight(self.cartao.layout().totalHeightForWidth(self.LARGURA))
        buraco = self._buraco()
        if buraco.isEmpty():
            x = (self.width() - self.cartao.width()) // 2
            y = (self.height() - self.cartao.height()) // 2
        else:
            x = int(buraco.center().x() - 60)
            y = int(buraco.bottom() + 16)
        self.cartao.move(max(16, min(x, self.width() - self.cartao.width() - 16)), max(16, y))
        self.update()

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cortina = QPainterPath()
        cortina.addRect(QRectF(self.rect()))
        buraco = self._buraco()
        if not buraco.isEmpty():
            luz = QPainterPath()
            luz.addRoundedRect(buraco, tokens.RADIUS_SM, tokens.RADIUS_SM)
            cortina = cortina.subtracted(luz)
        cor = QColor(tokens.SIDEBAR)
        cor.setAlpha(175)
        p.fillPath(cortina, cor)
        if not buraco.isEmpty():
            p.setPen(QColor(tokens.TEXTO_CLARO))
            p.drawRoundedRect(buraco, tokens.RADIUS_SM, tokens.RADIUS_SM)

    def eventFilter(self, objeto, evento):
        if objeto is self.parentWidget() and evento.type() == QEvent.Resize:
            self._ajustar()
        return False

    def keyPressEvent(self, evento):
        if evento.key() == Qt.Key_Escape:
            self.pular()
        elif evento.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Right):
            self.avancar()

    def mousePressEvent(self, evento):
        evento.accept()  # a tela de tras nao recebe o clique

    def avancar(self):
        if self._n == len(self._passos) - 1:
            self._fim("produtos")
            return
        self._n += 1
        self._mostrar()

    def pular(self):
        self._fim("dashboard")

    def _fim(self, chave):
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.terminou.emit(chave)
        self.deleteLater()
