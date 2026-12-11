"""Sugestoes de produto enquanto a atendente digita o NOME no campo do
codigo de barras (sem precisar do F1). Setas escolhem, Enter adiciona,
Esc fecha; sem navegar com as setas, Enter segue o fluxo de sempre
(PDV.processar_codigo)."""
from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from design import tokens
from services.pdv_service import pesquisar_produtos
from services.worker import rodar_em_thread
from telas.pdv.comum import _separar_multiplicador
from utils.formatacao import eh_fracionado, formatar_moeda, formatar_quantidade

MAX_SUGESTOES = 30      # linhas na lista (rola); acima disso avisa "ha mais"
LINHAS_VISIVEIS = 8     # altura da lista; o resto rola
ALTURA_LINHA = 48
ALTURA_AVISO = 36


def _linha(produto):
    """Nome + codigo / estoque / preco (kg mostra R$/kg)."""

    w = QWidget()
    w.setAttribute(Qt.WA_TransparentForMouseEvents)  # o clique vai pro item da lista
    w.setStyleSheet("background:transparent;")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(12, 0, 12, 0)

    col = QVBoxLayout()
    col.setSpacing(0)
    nome = QLabel(produto["nome"])
    nome.setStyleSheet(f"font-weight:700; color:{tokens.TEXTO};")
    codigo = QLabel(str(produto.get("codigo_barras") or produto.get("codigo") or ""))
    codigo.setStyleSheet(f"font-size:{tokens.TAMANHO_XS}px; color:{tokens.TEXTO_TERCIARIO};")
    col.addWidget(nome)
    col.addWidget(codigo)
    lay.addLayout(col, 1)

    unidade = produto.get("unidade") or "UN"
    estoque_n = produto.get("estoque") or 0
    sem = estoque_n <= 0
    estoque = QLabel("sem estoque" if sem else formatar_quantidade(estoque_n, unidade))
    estoque.setFixedWidth(100)
    estoque.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    estoque.setStyleSheet(
        f"font-size:{tokens.TAMANHO_SM}px; "
        + (f"color:{tokens.ERRO}; font-weight:700;" if sem else f"color:{tokens.TEXTO_SECUNDARIO};")
    )
    lay.addWidget(estoque)

    preco = formatar_moeda(produto.get("preco") or 0)
    if eh_fracionado(unidade):
        preco += f"/{unidade.lower()}"
    lbl_preco = QLabel(preco)
    lbl_preco.setFixedWidth(120)
    lbl_preco.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    lbl_preco.setStyleSheet(f"font-weight:800; color:{tokens.TEXTO};")
    lay.addWidget(lbl_preco)
    return w


def _buscar(termo, limite):
    # roda na thread de fundo: devolve o termo junto pra tela descartar
    # resposta velha (quem digitou mais enquanto a busca ainda voltava)
    return termo, pesquisar_produtos(termo, limite=limite)


class SugestoesMixin:

    def _iniciar_sugestoes(self):

        self._sugestao_navegada = False
        self._total_sugestoes = 0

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
            QListWidget::item {{ padding: 0; border-radius: {tokens.RADIUS_SM}px; }}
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

        # a busca vai pro servidor: fora da thread da tela, senao a janela
        # congela a cada tecla quando a rede/servidor esta lento. Pede 1 a
        # mais so' pra saber se existem outros alem dos listados.
        self._termo_sugestao = termo
        rodar_em_thread(
            self,
            _buscar,
            termo,
            MAX_SUGESTOES + 1,
            ao_sucesso=self._ao_buscar_sugestoes,
            ao_erro=self._ao_erro_sugestoes,
        )

    def _ao_erro_sugestoes(self, _erro):
        self._esconder_sugestoes()

    def _ao_buscar_sugestoes(self, resultado):
        termo, produtos = resultado
        # o campo mudou desde que a busca saiu: essa resposta e' velha
        if termo != getattr(self, "_termo_sugestao", None):
            return
        self._mostrar_sugestoes(produtos)

    def _mostrar_sugestoes(self, produtos):
        tem_mais = len(produtos) > MAX_SUGESTOES
        produtos = produtos[:MAX_SUGESTOES]
        if not produtos:
            self._esconder_sugestoes()
            return

        self.lista_sugestoes.clear()
        for p in produtos:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, p)
            item.setSizeHint(QSize(0, ALTURA_LINHA))
            self.lista_sugestoes.addItem(item)
            self.lista_sugestoes.setItemWidget(item, _linha(p))

        self._total_sugestoes = len(produtos)

        if tem_mais:
            aviso = QListWidgetItem()
            aviso.setFlags(Qt.NoItemFlags)  # nao selecionavel nem clicavel
            aviso.setSizeHint(QSize(0, ALTURA_AVISO))
            self.lista_sugestoes.addItem(aviso)
            rotulo = QLabel(f"Mais de {MAX_SUGESTOES} produtos — digite mais para filtrar")
            rotulo.setAlignment(Qt.AlignCenter)
            rotulo.setStyleSheet(
                f"background:transparent; color:{tokens.TEXTO_TERCIARIO}; "
                f"font-size:{tokens.TAMANHO_SM}px;"
            )
            self.lista_sugestoes.setItemWidget(aviso, rotulo)

        self._sugestao_navegada = False
        self.lista_sugestoes.setCurrentRow(-1)

        caixa = self.campo_codigo.parentWidget()
        altura = min(len(produtos), LINHAS_VISIVEIS) * ALTURA_LINHA + 6
        if tem_mais and len(produtos) <= LINHAS_VISIVEIS:
            altura += ALTURA_AVISO
        self.lista_sugestoes.setFixedSize(caixa.width(), altura)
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
        total = self._total_sugestoes  # sem a linha de aviso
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
