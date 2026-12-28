"""Ajuda e suporte: perguntas mais comuns, com busca, e o contato de quem
da' suporte. Abre pela bolinha no canto da janela, pelo menu do perfil e pelo
"Esqueceu a senha?" do login (sem ninguem conectado: so' as perguntas gerais)."""
from urllib.parse import quote

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from design import tokens
from design.busca_rapida import _norm
from design.icons import icone_pixmap
from design.widgets import BotaoSecundario, BotaoSucesso, CampoTexto, DialogoPadrao

# So' numeros, com 55 e DDD. Vazio = a janela mostra so' as perguntas.
WHATSAPP = "5597981283039"

# (assunto, pergunta, resposta)
PERGUNTAS = (
    ("Vendas e caixa", "Como faço uma venda?",
     "Abra o PDV (tecla F3), leia o código de barras ou digite o nome do produto e escolha a forma "
     "de pagamento. O estoque baixa sozinho."),
    ("Vendas e caixa", "Como vendo no fiado?",
     "No PDV, escolha o cliente (tecla F2) e, no pagamento, use Crediário. A dívida entra na ficha dele."),
    ("Vendas e caixa", "Como recebo o pagamento de um fiado?",
     "Abra Clientes, escolha o cliente e clique em Receber."),
    ("Vendas e caixa", "Como faço troca ou devolução?",
     "Abra Vendas, escolha a venda e clique em Devolução / troca. Se a venda foi no fiado, deixe "
     "\"Abater do fiado da cliente\" para descontar da conta dela. Se o botão não aparecer, "
     "peça a liberação para o administrador."),
    ("Vendas e caixa", "Como abro e fecho o caixa?",
     "Na tela Caixa, clique em Abrir Caixa e informe o troco. No fim do dia, clique em Fechar caixa, "
     "conte o dinheiro e confira o resultado."),
    ("Produtos", "Como cadastro um produto?",
     "Abra Produtos e clique em Novo produto. Para trazer muitos de uma vez, use o botão Importar."),
    ("Produtos", "O estoque está errado. Como corrijo?",
     "Abra Ajuste de estoque para acertar um produto. Para conferir a loja toda, use Contagem de inventário."),
    ("Computador e impressora", "A impressora não imprime. O que faço?",
     "Veja se ela está ligada, com papel e com o cabo firme. Depois abra Configurações, Impressora e "
     "cupom, e clique em Imprimir teste."),
    ("Computador e impressora", "Aparece “Servidor Offline”. O que faço?",
     "Veja se o computador principal da loja está ligado, com o Vertex aberto, e se os dois estão na "
     "mesma rede. Depois tente entrar de novo."),
    ("Computador e impressora", "O Vertex funciona sem internet?",
     "Sim. As vendas, o estoque e o caixa ficam no computador da loja. A internet é usada para "
     "atualizar, mandar mensagens e conferir a assinatura."),
    ("Computador e impressora", "Como atualizo o Vertex?",
     "Quando sai uma versão nova, o Vertex avisa. Escolha Atualizar agora e espere ele abrir de novo. "
     "Seus dados continuam guardados."),
    ("Senha e segurança", "Esqueci minha senha. E agora?",
     "Peça ao administrador da loja: em Configurações, Usuários, ele escolhe seu nome e clica em "
     "Redefinir senha. Se você é o administrador, fale com o suporte."),
    ("Senha e segurança", "Meus dados têm cópia de segurança?",
     "Sim. O Vertex faz backup sozinho enquanto está aberto no computador principal. O administrador "
     "confere em Configurações, Backup."),
)
# so' pro administrador de loja que tem cobranca
PERGUNTAS_ASSINATURA = (
    ("Assinatura", "Como pago a assinatura?",
     "Clique no seu nome, no canto de cima, e em Minha assinatura. Dá para pagar por Pix, boleto ou "
     "cartão. Quando o pagamento cai, o Vertex libera sozinho."),
    ("Assinatura", "Posso trocar de plano ou cancelar?",
     "Sim, em Minha assinatura. O que você já pagou vale até o fim do período."),
    ("Assinatura", "O que acontece se eu atrasar?",
     "Você continua vendendo por mais 10 dias. Depois disso, só as vendas novas param até o pagamento. "
     "Seus dados e as outras telas continuam abertos."),
)


def link_whatsapp(loja="", codigo=""):
    linhas = ["Olá! Preciso de ajuda com o Vertex ERP."]
    if loja:
        linhas.append(f"Loja: {loja}")
    if codigo:
        linhas.append(f"Código da loja: {codigo}")
    return f"https://wa.me/{WHATSAPP}?text={quote(chr(10).join(linhas) + chr(10))}"


def _numero_legivel():
    n = WHATSAPP[2:]
    return f"({n[:2]}) {n[2:-4]}-{n[-4:]}"


def _texto(texto, tamanho, cor, peso=400):
    lbl = QLabel(texto)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(
        f"background:transparent; border:none; color:{cor}; font-size:{tamanho}px; font-weight:{peso};"
    )
    return lbl


class BolinhaSuporte(QWidget):
    """Botao redondo que flutua no canto de baixo, por cima de qualquer tela.
    Da' pra arrastar se estiver na frente de alguma coisa: guarda a distancia
    ate' o canto, entao acompanha o tamanho da janela."""

    clicada = Signal()
    movida = Signal(list)  # [distancia da direita, distancia de baixo]

    LADO = 52
    MARGEM = 12

    def __init__(self, janela, canto=None):
        super().__init__(janela)
        try:
            self._canto = [max(0, int(canto[0])), max(0, int(canto[1]))]
        except (TypeError, ValueError, IndexError):
            self._canto = [self.MARGEM, self.MARGEM]
        self._inicio = self._pego = None
        self._arrastando = False
        self.setFixedSize(self.LADO, self.LADO)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Ajuda e suporte")
        self.setAccessibleName("Ajuda e suporte")
        # sem foco: o Enter do leitor de codigo nunca abre a ajuda no meio da venda
        self.setFocusPolicy(Qt.NoFocus)
        janela.installEventFilter(self)
        self.reposicionar()

    def reposicionar(self):
        area = self.parentWidget()
        x = area.width() - self.LADO - self._canto[0]
        y = area.height() - self.LADO - self._canto[1]
        self.move(max(0, x), max(0, y))
        self.raise_()

    def eventFilter(self, objeto, evento):
        if evento.type() == QEvent.Resize:
            self.reposicionar()
        return False

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self._inicio = evento.globalPosition().toPoint()
            self._pego = evento.position().toPoint()
            self._arrastando = False

    def mouseMoveEvent(self, evento):
        if self._inicio is None:
            return
        agora = evento.globalPosition().toPoint()
        if not self._arrastando:
            if (agora - self._inicio).manhattanLength() < QApplication.startDragDistance():
                return
            self._arrastando = True
        area = self.parentWidget()
        p = area.mapFromGlobal(agora) - self._pego
        self.move(QPoint(
            min(max(0, p.x()), area.width() - self.LADO), min(max(0, p.y()), area.height() - self.LADO),
        ))

    def mouseReleaseEvent(self, evento):
        if self._inicio is None or evento.button() != Qt.LeftButton:
            return
        self._inicio = None
        if self._arrastando:
            area = self.parentWidget()
            self._canto = [area.width() - self.LADO - self.x(), area.height() - self.LADO - self.y()]
            self.movida.emit(list(self._canto))
        elif self.rect().contains(evento.position().toPoint()):
            self.clicada.emit()

    def enterEvent(self, evento):
        self.update()
        super().enterEvent(evento)

    def leaveEvent(self, evento):
        self.update()
        super().leaveEvent(evento)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # aro da cor do cartao: destaca a bolinha tambem em cima de azul
        p.setPen(QPen(QColor(tokens.CARD), 2))
        p.setBrush(QColor(tokens.PRIMARIA_HOVER if self.underMouse() else tokens.PRIMARIA))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        lado = 24
        p.drawPixmap(
            (self.LADO - lado) // 2, (self.LADO - lado) // 2,
            icone_pixmap("message-circle", cor=tokens.TEXTO_SOBRE_COR, tamanho=lado),
        )


class ItemPergunta(QFrame):
    """A pergunta e' um botao; clicar abre ou fecha a resposta."""

    def __init__(self, assunto, pergunta, resposta, parent=None):
        super().__init__(parent)
        self._busca = _norm(f"{assunto} {pergunta} {resposta}")
        self.setObjectName("itemPergunta")
        self.setStyleSheet(
            f"#itemPergunta {{ background:{tokens.FUNDO}; border:none; border-radius:{tokens.RADIUS_MD}px; }}"
        )
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.botao = QPushButton(pergunta)
        self.botao.setCursor(Qt.PointingHandCursor)
        self.botao.setAutoDefault(False)
        self.botao.setMinimumHeight(48)
        self.botao.setStyleSheet(
            f"QPushButton {{ background:transparent; border:2px solid transparent; text-align:left;"
            f" padding:0 44px 0 14px; border-radius:{tokens.RADIUS_MD}px; color:{tokens.TEXTO};"
            f" font-size:{tokens.TAMANHO_MD}px; font-weight:600; }}"
            f"QPushButton:hover {{ color:{tokens.PRIMARIA}; }}"
            f"QPushButton:focus {{ border-color:{tokens.PRIMARIA}; }}"
        )
        dentro = QHBoxLayout(self.botao)
        dentro.setContentsMargins(0, 0, 14, 0)
        dentro.addStretch()
        self._seta = QLabel()
        self._seta.setStyleSheet("background:transparent; border:none;")
        self._seta.setAttribute(Qt.WA_TransparentForMouseEvents)
        dentro.addWidget(self._seta)
        col.addWidget(self.botao)
        self.lbl_resposta = _texto(resposta, tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        self.lbl_resposta.setContentsMargins(16, 0, 16, 16)
        col.addWidget(self.lbl_resposta)
        self.abrir(False)

    def abrir(self, aberta):
        self.lbl_resposta.setVisible(aberta)
        self._seta.setPixmap(
            icone_pixmap("chevron-down" if aberta else "chevron-right", cor=tokens.TEXTO_SECUNDARIO, tamanho=18)
        )

    def combina(self, palavras):
        return all(p in self._busca for p in palavras)


class DialogoSuporte(DialogoPadrao):

    def __init__(self, loja="", codigo="", cobranca=False, busca="", parent=None):
        super().__init__(
            "Ajuda e suporte", "Veja as respostas ou fale com a gente", "message-circle",
            largura=DialogoPadrao.MEDIO, parent=parent,
        )
        self._loja, self._codigo = loja, codigo

        self.campo = CampoTexto("O que você precisa? Ex.: impressora, fiado, senha")
        self.campo.setClearButtonEnabled(True)
        self.campo.textChanged.connect(self._filtrar)
        self.corpo.addWidget(self.campo)

        self.grupos, self.itens = {}, []
        for assunto, pergunta, resposta in PERGUNTAS + (PERGUNTAS_ASSINATURA if cobranca else ()):
            if assunto not in self.grupos:
                grupo = QWidget()
                col = QVBoxLayout(grupo)
                col.setContentsMargins(0, 8, 0, 0)
                col.setSpacing(8)
                col.addWidget(_texto(assunto, tokens.TAMANHO_LG, tokens.TEXTO, 700))
                self.grupos[assunto] = (grupo, [])
                self.corpo.addWidget(grupo)
            grupo, itens = self.grupos[assunto]
            item = ItemPergunta(assunto, pergunta, resposta)
            item.botao.clicked.connect(lambda _=False, i=item: self._alternar(i))
            grupo.layout().addWidget(item)
            itens.append(item)
            self.itens.append(item)

        self.lbl_vazio = _texto("", tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        self.lbl_vazio.setAlignment(Qt.AlignCenter)
        self.lbl_vazio.hide()
        self.corpo.addWidget(self.lbl_vazio)
        self.bt_codigo = None
        if codigo:
            self._mostrar_codigo()
        self.corpo.addStretch()

        self.bt_whatsapp = BotaoSucesso("Chamar no WhatsApp", icone_nome="message-circle")
        self.bt_whatsapp.setAutoDefault(False)
        self.bt_whatsapp.clicked.connect(self._chamar)
        if WHATSAPP:
            contato = QVBoxLayout()
            contato.setSpacing(0)
            contato.addWidget(_texto("Não achou a resposta?", tokens.TAMANHO_MD, tokens.TEXTO, 600))
            contato.addWidget(_texto(_numero_legivel(), tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO))
            self.rodape.addLayout(contato, 1)
        self.definir_botoes(self.bt_whatsapp, "Fechar")
        self.bt_whatsapp.setVisible(bool(WHATSAPP))
        self.ajustar_altura()
        self.campo.setText(busca)
        self.campo.setFocus()

    def _mostrar_codigo(self):
        col = QVBoxLayout()
        col.setContentsMargins(0, 8, 0, 0)
        col.setSpacing(4)
        col.addWidget(_texto("Código da loja", tokens.TAMANHO_LG, tokens.TEXTO, 700))
        col.addWidget(_texto(
            "Serve para o suporte achar a sua loja. Ele já vai na mensagem do WhatsApp deste "
            "computador. Se for chamar pelo celular, copie e envie junto.",
            tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO,
        ))
        numero = _texto(self._codigo, tokens.TAMANHO_SM, tokens.TEXTO)
        numero.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(numero)
        self.bt_codigo = BotaoSecundario("Copiar código")
        self.bt_codigo.setAutoDefault(False)
        self.bt_codigo.clicked.connect(self._copiar_codigo)
        col.addWidget(self.bt_codigo, 0, Qt.AlignLeft)
        self.corpo.addLayout(col)

    def _copiar_codigo(self):
        QGuiApplication.clipboard().setText(self._codigo)
        self.bt_codigo.setText("Código copiado")

    def _alternar(self, item):
        abrir = item.lbl_resposta.isHidden()
        for outro in self.itens:
            outro.abrir(outro is item and abrir)

    def _filtrar(self, texto):
        palavras = _norm(texto).split()
        achados = [i for i in self.itens if i.combina(palavras)]
        for grupo, itens in self.grupos.values():
            for item in itens:
                item.setVisible(item in achados)
                item.abrir(len(achados) == 1 and item in achados)
            grupo.setVisible(any(i in achados for i in itens))
        self.lbl_vazio.setText(
            "Nenhuma resposta com essas palavras. "
            + ("Chame no WhatsApp que a gente ajuda." if WHATSAPP else "Tente uma palavra mais simples.")
        )
        self.lbl_vazio.setVisible(not achados)

    def _chamar(self):
        QDesktopServices.openUrl(QUrl(link_whatsapp(self._loja, self._codigo)))


class PainelSuporte(DialogoSuporte):
    """A mesma ajuda numa telinha presa na bolinha, dentro da janela: nao
    cobre a tela toda e acompanha a bolinha quando ela ou a janela muda."""

    LARGURA = 420
    ALTURA = 520
    FOLGA = 12

    def __init__(self, bolinha, loja="", codigo="", cobranca=False):
        self._foco_antes = bolinha.window().focusWidget()
        super().__init__(loja, codigo, cobranca, parent=bolinha.parentWidget())
        self._bolinha = bolinha
        self.setWindowFlags(Qt.Widget)
        self.setObjectName("painelSuporte")
        self.setAttribute(Qt.WA_StyledBackground)
        raio = tokens.RADIUS_LG
        self.setStyleSheet(
            f"#painelSuporte {{ background:{tokens.CARD}; border:1px solid {tokens.BORDA_FORTE};"
            f" border-radius:{raio}px; }}"
        )
        self.layout().setContentsMargins(1, 1, 1, 1)
        self.cabecalho.setStyleSheet(
            f"#cabecalhoDialogo {{ background:{tokens.SIDEBAR}; border:none;"
            f" border-top-left-radius:{raio - 1}px; border-top-right-radius:{raio - 1}px; }}"
        )
        self._rodape_frame.setStyleSheet(
            f"#RodapeDialogo {{ background:{tokens.CARD}; border:none; border-top:1px solid {tokens.BORDA};"
            f" border-bottom-left-radius:{raio - 1}px; border-bottom-right-radius:{raio - 1}px; }}"
        )
        self.corpo.setContentsMargins(16, 16, 16, 16)
        self.rodape.setContentsMargins(16, 12, 16, 12)
        self.campo.setPlaceholderText("Ex.: impressora, fiado, senha")
        # o X e a propria bolinha ja' fecham
        self.bt_cancelar.hide()
        self._rodape_frame.setVisible(bool(WHATSAPP))
        bolinha.installEventFilter(self)
        bolinha.parentWidget().installEventFilter(self)
        self.finished.connect(self._ao_fechar)
        self.posicionar()

    def posicionar(self):
        area, bola = self.parentWidget().rect(), self._bolinha.geometry()
        em_cima = bola.top() - 2 * self.FOLGA
        embaixo = area.height() - bola.bottom() - 2 * self.FOLGA
        altura = min(self.ALTURA, max(em_cima, embaixo))
        self.setMinimumWidth(0)
        self.setFixedSize(min(self.LARGURA, area.width() - 2 * self.FOLGA), altura)
        x = min(max(self.FOLGA, bola.right() + 1 - self.width()), area.width() - self.width() - self.FOLGA)
        y = bola.top() - self.FOLGA - altura if em_cima >= embaixo else bola.bottom() + 1 + self.FOLGA
        self.move(x, y)

    def eventFilter(self, objeto, evento):
        if evento.type() in (QEvent.Resize, QEvent.Move):
            self.posicionar()
        return False

    def event(self, evento):
        # digitando aqui, Esc e Enter sao da ajuda, nao da venda que esta' atras
        if evento.type() == QEvent.ShortcutOverride and evento.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            evento.accept()
            return True
        return super().event(evento)

    def _ao_fechar(self, _resultado):
        self._bolinha.removeEventFilter(self)
        self.parentWidget().removeEventFilter(self)
        try:  # devolve o cursor pra onde estava (o campo do codigo, no PDV)
            if self._foco_antes is not None and self._foco_antes.isVisible():
                self._foco_antes.setFocus()
        except RuntimeError:
            pass  # a tela de antes ja' foi fechada
