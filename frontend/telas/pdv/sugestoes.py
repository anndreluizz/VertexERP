"""Sugestoes de produto enquanto a atendente digita o NOME no campo do
codigo de barras (sem precisar do F1). Setas escolhem, Enter adiciona,
Esc fecha; sem navegar com as setas, Enter segue o fluxo de sempre
(PDV.processar_codigo)."""
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from design import tokens
from services.pdv_service import pesquisar_produtos
from telas.pdv.comum import _separar_multiplicador
from utils.formatacao import formatar_moeda

MAX_SUGESTOES = 8
ALTURA_LINHA = 38


class SugestoesMixin:

    def _iniciar_sugestoes(self):

        self._sugestao_navegada = False

        self._timer_sugestoes = QTimer(self)
        self._timer_sugestoes.setSingleShot(True)
        self._timer_sugestoes.setInterval(250)  # espera parar de digitar
        self._timer_sugestoes.timeout.connect(self._atualizar_sugestoes)
        self.campo_codigo.textChanged.connect(lambda _t: self._timer_sugestoes.start())

        self.lista_sugestoes = QListWidget(self)
        self.lista_sugestoes.setFocusPolicy(Qt.NoFocus)  # foco fica no campo
        self.lista_sugestoes.setStyleSheet(f"""
            QListWidget {{ background: {tokens.CARD}; border: 1px solid {tokens.BORDA};
                           border-radius: {tokens.RADIUS_MD}px; color: {tokens.TEXTO};
                           font-size: {tokens.TAMANHO_MD}px; outline: 0; }}
            QListWidget::item {{ padding: 8px 12px; }}
            QListWidget::item:selected {{ background: {tokens.PRIMARIA_CLARA}; color: {tokens.TEXTO}; }}
        """)
        self.lista_sugestoes.itemClicked.connect(self._escolher_sugestao)
        self.lista_sugestoes.hide()

    def _esconder_sugestoes(self):
        self._timer_sugestoes.stop()
        self._sugestao_navegada = False
        self.lista_sugestoes.hide()

    def _atualizar_sugestoes(self):

        _, termo = _separar_multiplicador(self.campo_codigo.text().strip())

        # so' nome: codigo/codigo de barras (so' numeros) segue direto no Enter
        if len(termo) < 2 or termo.isdigit():
            self._esconder_sugestoes()
            return

        produtos = pesquisar_produtos(termo)[:MAX_SUGESTOES]
        if not produtos:
            self._esconder_sugestoes()
            return

        self.lista_sugestoes.clear()
        for p in produtos:
            item = QListWidgetItem(
                f"{p['nome']}      {formatar_moeda(p.get('preco') or 0)}"
                f"  ·  {p.get('estoque') or 0:g} em estoque"
            )
            item.setData(Qt.UserRole, p)
            self.lista_sugestoes.addItem(item)

        self._sugestao_navegada = False
        self.lista_sugestoes.setCurrentRow(-1)

        caixa = self.campo_codigo.parentWidget()
        self.lista_sugestoes.setFixedSize(
            caixa.width(), len(produtos) * ALTURA_LINHA + 6
        )
        self.lista_sugestoes.move(caixa.mapTo(self, QPoint(0, caixa.height() + 4)))
        self.lista_sugestoes.show()
        self.lista_sugestoes.raise_()

    def _escolher_sugestao(self, item):

        produto = item.data(Qt.UserRole)
        quantidade, _ = _separar_multiplicador(self.campo_codigo.text().strip())
        self._esconder_sugestoes()

        if self.adicionar_produto_ao_carrinho(produto, quantidade):
            self.campo_codigo.clear()
        self.campo_codigo.setFocus()

    def _tratar_tecla_sugestoes(self, evento):
        """True se a tecla foi das sugestoes (o chamador nao a processa mais)."""

        if self.lista_sugestoes.isHidden():
            return False

        tecla = evento.key()
        total = self.lista_sugestoes.count()
        linha = self.lista_sugestoes.currentRow()

        if tecla in (Qt.Key_Down, Qt.Key_Up):
            passo = 1 if tecla == Qt.Key_Down else -1
            self.lista_sugestoes.setCurrentRow(max(0, min(total - 1, linha + passo)))
            self._sugestao_navegada = True
            return True

        if tecla == Qt.Key_Escape:
            self._esconder_sugestoes()
            return True

        if tecla in (Qt.Key_Return, Qt.Key_Enter) and self._sugestao_navegada:
            self._escolher_sugestao(self.lista_sugestoes.currentItem())
            return True

        return False
