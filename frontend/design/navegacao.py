"""Navegação do Vertex: uma barra escura no topo com o menu (Início, PDV,
Vendas...) e o bloco do Header à direita. Um indicador desliza até o item
da tela aberta; o que não cabe na barra fica em "Mais".

A tela em si continua sendo um widget único dentro da PilhaPaginas -- a
barra só avisa qual foi escolhida (sinal `escolhida`) e destaca a atual.
"""
from PySide6.QtCore import QEasingCurve, QRectF, QEvent, QPropertyAnimation, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QWidget

from design import tokens
from design.fonts import familia_titulo
from design.icons import icone
from utils.acessibilidade import movimento_reduzido

CHAVE_INICIO = "dashboard"

# o que fica na barra, na ordem; o resto das telas do menu vai em "Mais"
PRINCIPAIS = ("dashboard", "pdv", "vendas", "produtos", "clientes", "caixa",
              "contas_pagar", "relatorios")
_ROTULO_CURTO = {"dashboard": "Início", "contas_pagar": "Boletos"}


class _Chip(QPushButton):
    """Item do menu: texto claro sobre a barra escura. O fundo do item ativo
    é o indicador que desliza (ver BarraMenu), por isso o chip em si fica
    transparente."""

    def __init__(self, texto):
        super().__init__(texto)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)  # anel so' pra quem navega por teclado
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)  # nunca encolhe o texto
        self.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{tokens.TEXTO_SIDEBAR};
                           border:2px solid transparent; border-radius:{tokens.RADIUS_SM}px;
                           padding:0 14px; font-size:{tokens.TAMANHO_BASE}px; font-weight:600; }}
            QPushButton:hover:!checked {{ background:{tokens.SIDEBAR_HOVER}; color:{tokens.TEXTO_CLARO}; }}
            QPushButton:checked {{ color:{tokens.TEXTO_CLARO}; }}
            QPushButton:focus {{ border-color:{tokens.TEXTO_SIDEBAR}; }}
        """)


class _Marca(QWidget):
    """Logo: triângulo do Vertex num quadrado azul. Um reflexo de luz passa
    ao abrir o app e quando o mouse encosta (ideia do ShinyText)."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = None
        self._anim = None

    def brilho(self):
        if movimento_reduzido() or (self._anim and self._anim.state() == QVariantAnimation.Running):
            return
        anim = QVariantAnimation(self)
        anim.setStartValue(-0.5)
        anim.setEndValue(1.5)
        anim.setDuration(700)
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._mover)
        anim.finished.connect(lambda: self._mover(None))
        self._anim = anim
        anim.start()

    def _mover(self, valor):
        self._pos = valor
        self.update()

    def enterEvent(self, evento):
        self.brilho()
        super().enterEvent(evento)

    def showEvent(self, evento):
        super().showEvent(evento)
        QTimer.singleShot(400, self.brilho)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        caminho = QPainterPath()
        caminho.addRoundedRect(self.rect(), 10, 10)
        p.fillPath(caminho, QColor(tokens.PRIMARIA))
        # "V" com a ponta redonda; o traço da direita é mais curto, como um vértice
        pena = QPen(QColor(tokens.TEXTO_CLARO), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pena)
        v = QPainterPath()
        v.moveTo(9.5, 9.5)
        v.lineTo(17, 24)
        v.lineTo(24.5, 9.5)
        p.drawPath(v)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tokens.TEXTO_CLARO))
        p.drawEllipse(QRectF(15, 7, 4, 4))  # ponto no meio: o "vértice"
        if self._pos is not None:
            p.setClipPath(caminho)
            x = self.width() * self._pos
            grad = QLinearGradient(x - 8, 0, x + 8, 0)
            cor = QColor(tokens.TEXTO_SOBRE_COR)
            for t, a in ((0.0, 0), (0.5, 90), (1.0, 0)):
                cor.setAlpha(a)
                grad.setColorAt(t, QColor(cor))
            p.fillRect(self.rect(), QBrush(grad))


class BarraMenu(QFrame):

    escolhida = Signal(str)

    def __init__(self, itens_menu, pode_abrir, parent=None):
        """itens_menu/pode_abrir: ITENS_MENU e pode_abrir_tela de
        telas.principal (passados de fora pra evitar import circular)."""
        super().__init__(parent)
        self.setObjectName("barraMenu")
        self.setFixedHeight(56)
        self.setStyleSheet(f"QFrame#barraMenu {{ background:{tokens.SIDEBAR}; border:none; }}")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(24, 0, 16, 0)
        self._layout.setSpacing(24)

        nome = QLabel("Vertex")
        nome.setStyleSheet(
            f"background:transparent; color:{tokens.TEXTO_CLARO}; font-size:{tokens.TAMANHO_XL}px; "
            f"font-weight:700; font-family:'{familia_titulo()}';"
        )
        erp = QLabel("ERP")
        erp.setStyleSheet(
            f"background:transparent; color:{tokens.TEXTO_SIDEBAR}; font-size:{tokens.TAMANHO_SM}px; "
            f"font-weight:600;"
        )
        bloco_marca = QHBoxLayout()
        bloco_marca.setSpacing(10)
        bloco_marca.addWidget(_Marca())
        bloco_marca.addWidget(nome)
        bloco_marca.addWidget(erp)
        self._layout.addLayout(bloco_marca)

        titulos = {chave: titulo for chave, _, titulo in itens_menu}
        icones = {chave: nome for chave, nome, _ in itens_menu}
        visiveis = [c for c, _, _ in itens_menu if pode_abrir(c)]

        self._trilho = QFrame()
        self._trilho.setObjectName("trilhoMenu")
        self._trilho.setFixedHeight(44)
        self._trilho.setStyleSheet(
            f"QFrame#trilhoMenu {{ background:{tokens.SIDEBAR_HOVER}; border:none; border-radius:{tokens.RADIUS_MD}px; }}"
        )
        trilho_layout = QHBoxLayout(self._trilho)
        trilho_layout.setContentsMargins(4, 4, 4, 4)
        trilho_layout.setSpacing(4)
        # criado antes dos chips, fica atras deles
        self._indicador = QFrame(self._trilho)
        self._indicador.setStyleSheet(
            f"background:{tokens.PRIMARIA}; border-radius:{tokens.RADIUS_SM}px;"
        )
        self._indicador.hide()
        # "tubelight": filete de luz no topo do item ativo, acompanha o indicador
        self._lampada = QFrame(self._trilho)
        self._lampada.setStyleSheet(f"background:{tokens.TEXTO_CLARO}; border-radius:2px;")
        self._lampada.hide()
        self._animacao = None

        self._chips = {}
        for chave in PRINCIPAIS:
            if chave in visiveis:
                chip = _Chip(_ROTULO_CURTO.get(chave, titulos.get(chave, chave)))
                chip.clicked.connect(lambda _=False, c=chave: self.escolhida.emit(c))
                trilho_layout.addWidget(chip)
                chip.installEventFilter(self)
                self._chips[chave] = chip

        # Configurações já tem a engrenagem do Header, no canto direito
        self._extras = [c for c in visiveis if c not in PRINCIPAIS and c != "config"]
        self._titulos = titulos
        self._chip_mais = None
        if self._extras:
            self._chip_mais = _Chip("Mais")
            self._chip_mais.setIcon(icone("chevron-down", cor=tokens.TEXTO_SIDEBAR, tamanho=14))
            self._chip_mais.setLayoutDirection(Qt.RightToLeft)  # seta depois do texto
            self._chip_mais.setIconSize(QSize(14, 14))
            self._chip_mais.clicked.connect(self._abrir_mais)
            trilho_layout.addWidget(self._chip_mais)
            self._chip_mais.installEventFilter(self)
            self._menu_mais = self._montar_menu_mais(icones)

        self._layout.addWidget(self._trilho)
        self._layout.addStretch(1)
        self._atual = None

    def _montar_menu_mais(self, icones):
        menu = QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        menu.setStyleSheet(f"""
            QMenu {{ background:{tokens.CARD}; border:1px solid {tokens.BORDA_FORTE};
                     border-radius:{tokens.RADIUS_MD}px; padding:8px; }}
            QMenu::item {{ padding:8px 20px 8px 12px; border-radius:{tokens.RADIUS_SM}px;
                           color:{tokens.TEXTO}; font-size:{tokens.TAMANHO_BASE}px; }}
            QMenu::item:selected {{ background:{tokens.PRIMARIA_CLARA}; color:{tokens.PRIMARIA}; }}
        """)
        for chave in self._extras:
            acao = menu.addAction(icone(icones.get(chave, "file-text"), cor=tokens.TEXTO_SECUNDARIO, tamanho=16),
                                  self._titulos.get(chave, chave))
            acao.triggered.connect(lambda _=False, c=chave: self.escolhida.emit(c))
        return menu

    def _abrir_mais(self):
        self._chip_mais.setChecked(self._atual in self._extras)  # o clique desmarca o botão
        self._menu_mais.exec(self._chip_mais.mapToGlobal(self._chip_mais.rect().bottomLeft()))

    def anexar(self, widget):
        """Bloco no fim da barra (o Header em modo na_barra)."""
        self._layout.addWidget(widget)

    def item(self, chave):
        """Botao da tela na barra (None se ela fica no "Mais")."""
        return self._chips.get(chave)

    @property
    def atual(self):
        return self._atual

    def selecionar(self, chave):
        self._atual = chave
        for c, chip in self._chips.items():
            chip.setChecked(c == chave)
        if self._chip_mais is not None:
            no_mais = chave in self._extras
            self._chip_mais.setChecked(no_mais)
            titulo = self._titulos.get(chave, "Mais") if no_mais else "Mais"
            self._chip_mais.setText(self._chip_mais.fontMetrics().elidedText(titulo, Qt.ElideRight, 150))
            self._chip_mais.updateGeometry()
            self._trilho.updateGeometry()  # o "Mais" mudou de largura: o trilho acompanha
        # no proximo ciclo: o texto do "Mais" acabou de mudar e o layout ainda nao refez a largura
        QTimer.singleShot(0, lambda: self._mover_indicador(animar=True))

    def _chip_ativo(self):
        return self._chips.get(self._atual) or (self._chip_mais if self._atual in self._extras else None)

    def _mover_indicador(self, animar):
        chip = self._chip_ativo()
        if chip is None:
            self._indicador.hide()
            self._lampada.hide()
            return
        self._trilho.layout().activate()  # o texto do chip pode ter mudado de largura
        alvo = chip.geometry()
        if animar and self._indicador.isVisible() and self.isVisible() and not movimento_reduzido():
            animacao = QPropertyAnimation(self._indicador, b"geometry", self)
            animacao.setDuration(180)
            animacao.setEndValue(alvo)
            animacao.setEasingCurve(QEasingCurve.OutCubic)
            animacao.valueChanged.connect(self._acompanhar_lampada)
            self._animacao = animacao  # guarda a referencia, senao o GC derruba no meio
            animacao.start()
        else:
            self._indicador.setGeometry(alvo)
        self._acompanhar_lampada(self._indicador.geometry()) if animar and self._animacao else self._acompanhar_lampada(alvo)
        self._indicador.show()
        self._lampada.show()
        self._lampada.raise_()

    def _acompanhar_lampada(self, geo):
        self._lampada.setGeometry(geo.x() + (geo.width() - 28) // 2, 0, 28, 3)

    def eventFilter(self, objeto, evento):
        # o item ativo mudou de lugar ou de largura (janela, texto do "Mais"): o indicador acompanha
        if evento.type() in (QEvent.Resize, QEvent.Move) and objeto is self._chip_ativo():
            self._mover_indicador(animar=False)
        return super().eventFilter(objeto, evento)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._reposicionar()

    def showEvent(self, evento):
        super().showEvent(evento)
        self._reposicionar()

    def _reposicionar(self):
        # layout mudou (janela, fonte do "Mais"): cola o indicador sem animar
        if self._animacao is not None:
            self._animacao.stop()
        self._layout.activate()
        self._mover_indicador(animar=False)
