"""Toast: aviso rapido que some sozinho e NAO bloqueia nada.

Pra confirmacao ("Backup gerado", "Venda cancelada"). Decisao que muda ou
apaga algo continua sendo modal (design.alteracoes / widgets.dialogs).
`informar()` e' o QMessageBox.information com juizo: texto curto vira toast,
texto longo (relatorio, passo a passo) continua dialogo."""

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMessageBox, QPushButton,
)

from design import tokens
from design.fonts import fonte
from utils.acessibilidade import movimento_reduzido

DURACAO_MS = 2500
LIMITE_TOAST = 90  # acima disso (ou com quebra de linha) o texto pede dialogo

_ativo = {}  # janela -> toast, pra um novo aviso trocar o anterior


class Toast(QFrame):

    def __init__(self, janela, texto, acao=None, ao_acao=None, duracao=DURACAO_MS):
        super().__init__(janela)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("toast")
        self.setStyleSheet(
            f"#toast{{background:{tokens.SIDEBAR};"
            f"border-radius:{tokens.RADIUS_MD}px;}}"
            f"#toast QLabel{{color:{tokens.TEXTO_CLARO};}}"
        )
        # role pro leitor de tela falar o aviso
        self.setAccessibleName(texto)
        if acao is None:
            self.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.rotulo = QLabel(texto, self)
        self.rotulo.setWordWrap(True)
        self.rotulo.setFont(fonte(tokens.TAMANHO_SM))

        linha = QHBoxLayout(self)
        linha.setContentsMargins(24, 16, 24, 16)
        linha.setSpacing(16)
        linha.addWidget(self.rotulo, 1)

        self.botao = None
        if acao is not None:
            self.botao = QPushButton(acao, self)
            self.botao.setCursor(Qt.PointingHandCursor)
            self.botao.setStyleSheet(
                f"QPushButton{{background:transparent; border:none;"
                f"color:{tokens.TEXTO_CLARO}; font-weight:700;"
                f"padding:8px 8px; border-radius:{tokens.RADIUS_MD}px;}}"
                f"QPushButton:hover{{background:{tokens.SIDEBAR_HOVER};}}"
            )
            self.botao.clicked.connect(lambda: (ao_acao and ao_acao(), self._sair()))
            linha.addWidget(self.botao)

        self._efeito = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._efeito)

        self._posicionar(janela)
        self.show()
        self.raise_()
        self._animar(0.0, 1.0)
        # timer filho do toast: morre junto com ele (singleShot solto chamaria
        # um objeto Qt ja destruido se a janela fechasse antes)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._sair)
        self._timer.start(duracao)

    def _posicionar(self, janela):
        largura = min(janela.width() - 48, 520)
        self.setFixedWidth(max(largura, 200))
        self.adjustSize()
        self.move(
            (janela.width() - self.width()) // 2,
            janela.height() - self.height() - 32,
        )

    def _animar(self, de, para, ao_terminar=None):
        if movimento_reduzido():
            self._efeito.setOpacity(para)
            if ao_terminar:
                ao_terminar()
            return
        anim = QPropertyAnimation(self._efeito, b"opacity", self)
        anim.setDuration(tokens.DURACAO_NORMAL)
        anim.setStartValue(de)
        anim.setEndValue(para)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        if ao_terminar:
            anim.finished.connect(ao_terminar)
        self._anim = anim  # guarda: o GC derruba animacao sem dono
        anim.start()

    def _sair(self):
        if getattr(self, "_saindo", False):
            return
        self._saindo = True
        try:
            self._animar(1.0, 0.0, self.deleteLater)
        except RuntimeError:
            pass  # janela ja foi destruida


def toast(parent, texto, acao=None, ao_acao=None, duracao=DURACAO_MS):
    """Mostra o aviso na janela de `parent` (ou na ativa). Sem janela
    nenhuma, cai pro QMessageBox -- o aviso nunca se perde. `acao` e' o
    rotulo de um botao opcional (ex.: "Desfazer")."""
    from PySide6.QtWidgets import QApplication

    janela = parent.window() if parent is not None else QApplication.activeWindow()
    if janela is None or not janela.isVisible():
        QMessageBox.information(parent, "Aviso", texto)
        return None

    anterior = _ativo.pop(janela, None)
    if anterior is not None:
        try:
            anterior.deleteLater()
        except RuntimeError:
            pass

    novo = Toast(janela, texto, acao, ao_acao, duracao)
    _ativo[janela] = novo
    novo.destroyed.connect(lambda *_, j=janela: _ativo.pop(j, None))
    return novo


def informar(parent, titulo, texto):
    """Substitui QMessageBox.information: curto = toast, longo = dialogo."""
    texto = str(texto)
    if len(texto) <= LIMITE_TOAST and "\n" not in texto:
        toast(parent, texto)
        return
    QMessageBox.information(parent, titulo, texto)


def executar_com_desfazer(parent, texto, acao, segundos=5):
    """Faz `acao` so' depois de `segundos`, a menos que o usuario toque em
    "Desfazer" -- no lugar de perguntar "tem certeza?" antes. Sem janela
    visivel (nao da pra oferecer o desfazer), executa na hora."""
    from PySide6.QtWidgets import QApplication

    janela = parent.window() if parent is not None else QApplication.activeWindow()
    if janela is None or not janela.isVisible():
        acao()
        return

    estado = {"desfeito": False}

    def _desfazer():
        estado["desfeito"] = True

    toast(parent, texto, "Desfazer", _desfazer, duracao=segundos * 1000)

    def _executar():
        if not estado["desfeito"]:
            acao()

    QTimer.singleShot(segundos * 1000, _executar)
