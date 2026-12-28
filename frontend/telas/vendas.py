from datetime import date, datetime, timedelta
from html import escape

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from widgets.dialogs.message_dialog import perguntar
from design.lista import PainelFixo, pagina_rolavel
from design.seletor import Seletor
from design import tokens
from design.fonts import familia_titulo
from design.icons import icone, icone_pixmap
from design.widgets import Avatar, Badge, BotaoPerigo, BotaoPrimario, BotaoSecundario, Card, CardKPI
from services import (
    api, comprovante_service, impressora_termica_service, preferencias_service,
)
from services.venda_service import (
    cancelar_venda,
    listar_devolucoes,
    listar_vendas_periodo,
    resumo_vendedores,
)
from services.loja_service import listar_lojas
from services.worker import em_paralelo, rodar_em_thread
from telas.devolucao_dialog import DevolucaoDialog
from utils.formatacao import NOMES_FORMA, eh_fracionado, formatar_moeda, formatar_quantidade
from utils.periodo import intervalo_mes, meses_recentes
from widgets.tables.standard_table import StandardTable
from widgets.toast import informar

_NOMES_FORMA = NOMES_FORMA

_NOMES_STATUS = {
    "FINALIZADA": "Finalizada",
    "CANCELADA": "Cancelada",
    "ABERTA": "Suspensa",
}


def _data_curta(data_iso):
    # fiado lancado pela ficha fica sem hora (00:00): mostra so o dia
    dt = datetime.fromisoformat(data_iso)
    return dt.strftime("%d/%m" if (dt.hour, dt.minute) == (0, 0) else "%d/%m %H:%M")


def _forma_da_venda(venda):
    forma = _NOMES_FORMA.get(venda["forma_pagamento"], venda["forma_pagamento"])
    if venda.get("forma_pagamento_2"):
        forma += " + " + _NOMES_FORMA.get(
            venda["forma_pagamento_2"], venda["forma_pagamento_2"]
        )
    return forma


_VARIANTE_FORMA = {"PIX": "info", "CARTAO": "info", "DINHEIRO": "sucesso", "PRAZO": "alerta"}
_VARIANTE_STATUS = {"FINALIZADA": "sucesso", "CANCELADA": "erro"}


def _celula_selo(texto, variante):
    """Selo colorido dentro da célula (o clique passa pra linha)."""
    w = QWidget()
    w.setAttribute(Qt.WA_TransparentForMouseEvents)
    h = QHBoxLayout(w)
    h.setContentsMargins(8, 0, 8, 0)
    h.addWidget(Badge(texto, variante), 0, Qt.AlignVCenter)
    h.addStretch()
    return w


def _celula_pessoa(nome):
    w = QWidget()
    w.setAttribute(Qt.WA_TransparentForMouseEvents)
    h = QHBoxLayout(w)
    h.setContentsMargins(8, 0, 8, 0)
    h.setSpacing(8)
    h.addWidget(Avatar(nome if nome != "—" else "?", 28))
    lbl = QLabel(nome)
    lbl.setStyleSheet(f"background:transparent; border:none; font-weight:700; color:{tokens.TEXTO};")
    h.addWidget(lbl, 1)
    return w


def _contexto(card, texto):
    """Linha de contexto abaixo do valor do cartão (ex.: ticket médio)."""
    card.lbl_variacao.setText(texto)
    card.lbl_variacao.setStyleSheet(
        f"background:transparent; font-size:{tokens.TAMANHO_XS}px; "
        f"color:{'rgba(255,255,255,0.8)' if getattr(card, '_destaque', False) else tokens.TEXTO_TERCIARIO};"
    )
    card.lbl_variacao.show()


def _estilo_data(campo):
    campo.setCalendarPopup(True)
    campo.setDisplayFormat("dd/MM/yyyy")
    campo.setMinimumHeight(38)
    campo.setStyleSheet(f"""
        QDateEdit {{
            border: 1.5px solid {tokens.BORDA}; border-radius: {tokens.RADIUS_SM}px;
            padding: 0 10px; font-size: {tokens.TAMANHO_BASE}px; color: {tokens.TEXTO};
            background: {tokens.CARD};
        }}
        QDateEdit:focus {{ border-color: {tokens.PRIMARIA}; }}
    """)


class Vendas(QWidget):
    """Histórico de vendas por período: quanto cada vendedora vendeu
    (cada uma entra com o próprio login, então a vendedora é o usuário
    da venda), os itens de cada venda e as ações de devolução/troca e
    cancelamento."""

    voltar = Signal()
    # (crédito, cliente {"id", "nome"} ou None) -- PrincipalWindow abre
    # o PDV com isso (ver PDV.iniciar_troca)
    troca_iniciada = Signal(float, object)

    def __init__(self):
        super().__init__()

        self.vendas = []
        self.nomes_loja = {}
        self.venda_atual = None
        self.devolucoes_atual = []
        self._carregando = False

        self.setStyleSheet(f"background:{tokens.FUNDO};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(16)

        layout.addLayout(self._construir_cabecalho())

        # tudo abaixo do título rola junto: filtros e cards somem ao descer
        # a lista; a ficha da venda acompanha a rolagem
        rolagem_pagina, layout = pagina_rolavel(layout)
        layout.addLayout(self._construir_filtros())

        kpis = QGridLayout()
        kpis.setSpacing(16)
        self.card_total = CardKPI("Vendido no período", "dollar-sign", tokens.PRIMARIA, destaque=True)
        self.card_quantidade = CardKPI("Vendas", "shopping-cart", tokens.SECUNDARIA)
        self.card_devolvido = CardKPI("Devoluções", "refresh-cw", tokens.ALERTA)
        kpis.addWidget(self.card_total, 0, 0)
        kpis.addWidget(self.card_quantidade, 0, 1)
        kpis.addWidget(self.card_devolvido, 0, 2)
        # Vendedor: a lista das proprias vendas com valor, sem os totais
        self._financeiro = api.usuario_tem_permissao("financeiro.ver")
        if self._financeiro:
            layout.addLayout(kpis)
        else:
            for card in (self.card_total, self.card_quantidade, self.card_devolvido):
                card.hide()

        corpo = QHBoxLayout()
        corpo.setSpacing(16)

        self.tabela = StandardTable(
            ["Nº", "Data", "Loja", "Cliente", "Vendedora", "Pagamento", "Total", "Situação"]
        )
        self.tabela.itemSelectionChanged.connect(self._ao_selecionar)
        # selos são widgets de célula: largura fixa pra não cortar o texto
        cab = self.tabela.horizontalHeader()
        cab.setSectionResizeMode(3, QHeaderView.Stretch)  # cliente leva a folga
        for coluna, largura in ((0, 72), (1, 92), (2, 90), (4, 100), (5, 125), (6, 115), (7, 120)):
            cab.setSectionResizeMode(coluna, QHeaderView.Fixed)
            self.tabela.setColumnWidth(coluna, largura)
        # a tabela mostra todas as linhas (quem rola é a página)
        self.tabela.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabela.model().rowsInserted.connect(self._ajustar_altura_tabela)
        self.tabela.model().rowsRemoved.connect(self._ajustar_altura_tabela)
        self._ajustar_altura_tabela()
        corpo.addWidget(self.tabela, 3, Qt.AlignTop)

        lateral = QVBoxLayout()
        lateral.setSpacing(16)
        # vendedoras sao poucas (2-3 linhas): tamanho fixo, o resto vai pros
        # itens da venda -- antes os dois dividiam e a lista de itens sumia
        card_vendedoras = self._construir_card_vendedoras()
        card_vendedoras.setVisible(self._financeiro)
        lateral.addWidget(card_vendedoras)
        lateral.addWidget(self._construir_card_detalhe(), stretch=1)
        painel_lateral = QWidget()
        painel_lateral.setLayout(lateral)
        corpo.addWidget(PainelFixo(painel_lateral, rolagem_pagina, altura_da_janela=True), 2)

        layout.addLayout(corpo, stretch=1)

        # só carrega quando a tela é aberta (ver PrincipalWindow._exibir_pagina)
        self._periodo_rapido(0, carregar=False)

    def _ajustar_altura_tabela(self, *_):
        altura = (
            self.tabela.horizontalHeader().height()
            + self.tabela.verticalHeader().defaultSectionSize() * self.tabela.rowCount()
            + 2
        )
        self.tabela.setFixedHeight(max(altura, 200))

    # ======================================
    # CONSTRUÇÃO
    # ======================================

    def _construir_cabecalho(self):

        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(16)

        bt_voltar = QPushButton()
        bt_voltar.setFixedSize(36, 36)
        bt_voltar.setCursor(Qt.PointingHandCursor)
        bt_voltar.setIcon(icone("chevron-left", cor=tokens.TEXTO_SECUNDARIO, tamanho=18))
        bt_voltar.setToolTip("Voltar")
        bt_voltar.setAccessibleName("Voltar")
        bt_voltar.setStyleSheet(f"""
            QPushButton {{
                background:{tokens.CARD}; border:1px solid {tokens.BORDA};
                border-radius:{tokens.RADIUS_SM}px;
            }}
            QPushButton:hover {{ background:{tokens.FUNDO}; }}
        """)
        bt_voltar.clicked.connect(self.voltar.emit)

        col_titulo = QVBoxLayout()
        col_titulo.setSpacing(0)

        titulo = QLabel("Vendas")
        titulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_XXL}px; font-family:'{familia_titulo()}';
            font-weight:700; color:{tokens.TEXTO};
        """)
        subtitulo = QLabel(
            "Histórico de vendas, total por vendedora, devoluções e trocas."
        )
        subtitulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_MD}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)
        col_titulo.addWidget(titulo)
        col_titulo.addWidget(subtitulo)

        cabecalho.addWidget(bt_voltar)
        cabecalho.addLayout(col_titulo)
        cabecalho.addStretch()

        bt_imprimir = BotaoSecundario("Imprimir", icone_nome="printer")
        bt_imprimir.setToolTip("Imprime as vendas da lista, com os itens de cada uma")
        bt_imprimir.clicked.connect(self.imprimir)
        # imprime o total por forma de pagamento
        bt_imprimir.setVisible(api.usuario_tem_permissao("financeiro.ver"))
        cabecalho.addWidget(bt_imprimir)

        return cabecalho

    def _construir_filtros(self):

        filtros = QHBoxLayout()
        filtros.setSpacing(8)

        self.chips_periodo = {}
        for rotulo, dias in (("Hoje", 0), ("7 dias", 6), ("30 dias", 29)):
            bt = QPushButton(rotulo)
            bt.setCheckable(True)
            bt.setFixedHeight(34)
            bt.setCursor(Qt.PointingHandCursor)
            bt.setStyleSheet(f"""
                QPushButton {{ padding:0 16px; border-radius:17px; font-weight:700;
                    font-size:{tokens.TAMANHO_SM}px; color:{tokens.TEXTO_SECUNDARIO};
                    background:{tokens.CARD}; border:1px solid {tokens.BORDA}; }}
                QPushButton:hover {{ background:{tokens.FUNDO}; }}
                QPushButton:checked {{ font-weight:700; color:{tokens.PRIMARIA};
                    background:{tokens.PRIMARIA_CLARA}; border-color:{tokens.PRIMARIA_CLARA}; }}
            """)
            bt.clicked.connect(lambda _=False, d=dias: self._periodo_rapido(d))
            self.chips_periodo[dias] = bt
            filtros.addWidget(bt)

        # mes fechado: preenche as datas de/ate
        self.combo_mes = Seletor()
        self.combo_mes.setMinimumHeight(38)
        self.combo_mes.addItem("Mês…")
        self.combo_mes.addItems(meses_recentes())
        self.combo_mes.currentTextChanged.connect(self._escolher_mes)
        filtros.addWidget(self.combo_mes)

        filtros.addSpacing(12)

        self.data_inicio = QDateEdit()
        _estilo_data(self.data_inicio)
        self.data_fim = QDateEdit()
        _estilo_data(self.data_fim)

        lbl_ate = QLabel("até")
        lbl_ate.setStyleSheet(f"background:transparent; color:{tokens.TEXTO_SECUNDARIO};")

        filtros.addWidget(self.data_inicio)
        filtros.addWidget(lbl_ate)
        filtros.addWidget(self.data_fim)

        self.filtro_vendedora = Seletor()
        self.filtro_vendedora.setMinimumHeight(38)
        self.filtro_vendedora.setMinimumWidth(200)
        self.filtro_vendedora.addItem("Todas as vendedoras", None)
        self.filtro_vendedora.currentIndexChanged.connect(self._aplicar_filtro_vendedora)
        filtros.addWidget(self.filtro_vendedora)

        # so' aparece com mais de uma loja (ver _ao_carregar)
        self.filtro_loja = Seletor()
        self.filtro_loja.setMinimumHeight(38)
        self.filtro_loja.addItem("Todas as lojas", None)
        self.filtro_loja.setVisible(False)
        self.filtro_loja.currentIndexChanged.connect(self.carregar)
        filtros.addWidget(self.filtro_loja)

        bt_buscar = BotaoPrimario("Buscar", icone_nome="search")
        bt_buscar.clicked.connect(self.carregar)
        filtros.addWidget(bt_buscar)

        filtros.addStretch()

        return filtros

    def _titulo_card(self, texto):
        lbl = QLabel(texto)
        lbl.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_MD}px;
            font-weight:700; color:{tokens.TEXTO};
        """)
        return lbl

    def _construir_card_vendedoras(self):

        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        layout.addWidget(self._titulo_card("Por vendedora"))

        self.tabela_vendedoras = StandardTable(
            ["Vendedora", "Vendas", "Vendido", "Devolvido", "Líquido"]
        )
        self.tabela_vendedoras.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.tabela_vendedoras.setColumnWidth(0, 112)
        self.tabela_vendedoras.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tabela_vendedoras.setColumnWidth(1, 68)
        self.tabela_vendedoras.setFixedHeight(130)
        self.tabela_vendedoras.verticalHeader().setDefaultSectionSize(40)
        layout.addWidget(self.tabela_vendedoras)

        return card

    def _construir_card_detalhe(self):

        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        topo_detalhe = QHBoxLayout()
        self.lbl_detalhe = self._titulo_card("Selecione uma venda")
        topo_detalhe.addWidget(self.lbl_detalhe)
        topo_detalhe.addStretch()
        self.selo_detalhe = Badge("", "neutro")
        self.selo_detalhe.hide()
        topo_detalhe.addWidget(self.selo_detalhe)
        layout.addLayout(topo_detalhe)

        self.lbl_detalhe_info = QLabel()
        self.lbl_detalhe_info.setWordWrap(True)
        self.lbl_detalhe_info.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)
        layout.addWidget(self.lbl_detalhe_info)

        self.tabela_itens = StandardTable(["Produto", "Qtd", "Valor", "Devolvido"])
        self.tabela_itens.setMinimumHeight(90)
        layout.addWidget(self.tabela_itens, stretch=1)

        botoes = QHBoxLayout()

        self.bt_cancelar = BotaoPerigo("Cancelar venda")
        self.bt_cancelar.clicked.connect(self.cancelar_venda_atual)
        self.bt_cancelar.setVisible(api.usuario_tem_permissao("vendas.cancelar"))

        self.bt_devolver = BotaoPrimario("Devolução / troca", icone_nome="refresh-cw")
        self.bt_devolver.clicked.connect(self.abrir_devolucao)
        self.bt_devolver.setVisible(api.usuario_tem_permissao("vendas.devolver"))

        botoes.addWidget(self.bt_cancelar)
        botoes.addStretch()
        botoes.addWidget(self.bt_devolver)
        layout.addLayout(botoes)

        self._mostrar_detalhe(None)

        return card

    # ======================================
    # CARREGAMENTO
    # ======================================

    def _periodo_rapido(self, dias, carregar=True):
        if hasattr(self, "combo_mes"):  # botao rapido: o mes escolhido deixa de valer
            self.combo_mes.blockSignals(True)
            self.combo_mes.setCurrentIndex(0)
            self.combo_mes.blockSignals(False)
        if hasattr(self, "chips_periodo"):
            for d, bt in self.chips_periodo.items():
                bt.setChecked(d == dias)
        hoje = date.today()
        self.data_fim.setDate(QDate(hoje.year, hoje.month, hoje.day))
        inicio = hoje - timedelta(days=dias)
        self.data_inicio.setDate(QDate(inicio.year, inicio.month, inicio.day))
        if carregar:
            self.carregar()

    def _escolher_mes(self, rotulo):
        mes = intervalo_mes(rotulo)
        if not mes:
            return
        for bt in self.chips_periodo.values():
            bt.setChecked(False)
        for campo, dia in ((self.data_inicio, mes[0]), (self.data_fim, mes[1])):
            campo.setDate(QDate(dia.year, dia.month, dia.day))
        self.carregar()

    def _periodo(self):
        inicio = self.data_inicio.date().toPython()
        fim = self.data_fim.date().toPython()
        if inicio > fim:
            inicio, fim = fim, inicio
        return inicio, fim

    def carregar(self):

        if self._carregando:
            return

        self._carregando = True
        inicio, fim = self._periodo()
        loja_id = self.filtro_loja.currentData()

        rodar_em_thread(
            self,
            em_paralelo,
            (listar_vendas_periodo, inicio, fim, None, loja_id),
            (resumo_vendedores, inicio, fim, loja_id),
            (listar_lojas, True),
            ao_sucesso=self._ao_carregar,
            ao_erro=self._ao_carregar_erro,
            ao_finalizar=self._ao_carregar_finalizado,
        )

    def _ao_carregar(self, resultado):

        # nada mudou desde a última carga: não refaz a tabela toda
        if resultado == getattr(self, "_ultima_carga", None):
            return
        self._ultima_carga = resultado

        vendas, resumo, lojas = resultado

        self.nomes_loja = {l["id"]: l["nome"] for l in lojas}
        if self.filtro_loja.count() == 1 and len(lojas) > 1:
            self.filtro_loja.blockSignals(True)
            for loja in lojas:
                if loja["ativa"]:
                    self.filtro_loja.addItem(loja["nome"], loja["id"])
            self.filtro_loja.blockSignals(False)
        self.filtro_loja.setVisible(len(lojas) > 1)
        self.tabela.setColumnHidden(2, len(lojas) <= 1)

        # suspensas não são venda ainda (sem pagamento, sem baixa)
        self.vendas = [v for v in vendas if v["status"] != "ABERTA"]
        self.resumo = resumo

        selecionada = self.filtro_vendedora.currentData()
        self.filtro_vendedora.blockSignals(True)
        self.filtro_vendedora.clear()
        self.filtro_vendedora.addItem("Todas as vendedoras", None)
        for linha in resumo:
            self.filtro_vendedora.addItem(linha["usuario_nome"] or "—", linha["usuario_id"])
        indice = self.filtro_vendedora.findData(selecionada)
        self.filtro_vendedora.setCurrentIndex(max(indice, 0))
        self.filtro_vendedora.blockSignals(False)

        self._preencher_vendedoras()
        self._aplicar_filtro_vendedora()

    def _ao_carregar_erro(self, erro):
        QMessageBox.critical(self, "Erro", f"Não foi possível carregar as vendas.\n\n{erro}")

    def _ao_carregar_finalizado(self):
        self._carregando = False

    def _preencher_vendedoras(self):

        self.tabela_vendedoras.setRowCount(len(self.resumo))

        for linha, item in enumerate(self.resumo):
            valores = [
                item["usuario_nome"] or "—",
                str(item["quantidade_vendas"]),
                formatar_moeda(float(item["total_vendido"])),
                formatar_moeda(float(item["total_devolvido"])),
                formatar_moeda(float(item["total_liquido"])),
            ]
            for coluna, texto in enumerate(valores):
                self.tabela_vendedoras.setItem(
                    linha, coluna, QTableWidgetItem("" if coluna == 0 else texto))
            self.tabela_vendedoras.setCellWidget(linha, 0, _celula_pessoa(valores[0]))

        self.card_total.definir_valor(
            formatar_moeda(sum(float(i["total_liquido"]) for i in self.resumo))
        )
        self.card_quantidade.definir_valor(
            str(sum(i["quantidade_vendas"] for i in self.resumo))
        )
        total_devolvido = sum(float(i["total_devolvido"]) for i in self.resumo)
        self.card_devolvido.definir_valor(formatar_moeda(total_devolvido))
        qtd = sum(i["quantidade_vendas"] for i in self.resumo)
        bruto = sum(float(i["total_vendido"]) for i in self.resumo)
        _contexto(self.card_total, f"{qtd} vendas no período")
        _contexto(self.card_quantidade,
                  f"ticket médio {formatar_moeda(bruto / qtd)}" if qtd else "nenhuma venda")
        _contexto(self.card_devolvido,
                  f"{total_devolvido / bruto * 100:.1f}% do vendido".replace(".", ",") if bruto else "sem devoluções")

    def _vendas_filtradas(self):
        usuario_id = self.filtro_vendedora.currentData()
        if usuario_id is None:
            return self.vendas
        return [v for v in self.vendas if v.get("usuario_id") == usuario_id]

    def _aplicar_filtro_vendedora(self, *_):

        vendas = self._vendas_filtradas()

        self.tabela.blockSignals(True)
        self.tabela.setRowCount(len(vendas))

        for linha, venda in enumerate(vendas):
            data = datetime.fromisoformat(venda["data"]).strftime("%d/%m %H:%M")
            valores = [
                str(venda["id"]),
                data,
                self.nomes_loja.get(venda.get("loja_id"), "—"),
                venda.get("cliente_nome") or "—",
                venda.get("usuario_nome") or "—",
                _forma_da_venda(venda),
                formatar_moeda(float(venda["valor_total"])),
                _NOMES_STATUS.get(venda["status"], venda["status"]),
            ]
            for coluna, texto in enumerate(valores):
                # pagamento e situação viram selo (widget); o item vazio segura a seleção
                item = QTableWidgetItem("" if coluna in (5, 7) else texto)
                item.setData(Qt.UserRole, venda["id"])
                if venda["status"] == "CANCELADA":
                    item.setForeground(Qt.gray)
                if coluna == 6:
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                if coluna == 6:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabela.setItem(linha, coluna, item)

            self.tabela.setCellWidget(linha, 5, _celula_selo(
                _forma_da_venda(venda), _VARIANTE_FORMA.get(venda["forma_pagamento"], "neutro")))
            self.tabela.setCellWidget(linha, 7, _celula_selo(
                _NOMES_STATUS.get(venda["status"], venda["status"]),
                _VARIANTE_STATUS.get(venda["status"], "alerta")))
            self.tabela.verticalHeader().setDefaultSectionSize(46)
            self._ajustar_altura_tabela()

        self.tabela.blockSignals(False)
        self.tabela.clearSelection()
        self._mostrar_detalhe(None)

    # ======================================
    # DETALHE DA VENDA
    # ======================================

    def _ao_selecionar(self):

        linhas = self.tabela.selectionModel().selectedRows()
        if not linhas:
            self._mostrar_detalhe(None)
            return

        venda_id = self.tabela.item(linhas[0].row(), 0).data(Qt.UserRole)
        venda = next((v for v in self.vendas if v["id"] == venda_id), None)

        self.venda_atual = venda
        self.devolucoes_atual = []
        self._mostrar_detalhe(venda)

        rodar_em_thread(
            self,
            listar_devolucoes,
            venda_id,
            ao_sucesso=self._ao_carregar_devolucoes,
        )

    def _ao_carregar_devolucoes(self, devolucoes):
        if self.venda_atual and devolucoes and devolucoes[0]["venda_id"] != self.venda_atual["id"]:
            return
        self.devolucoes_atual = devolucoes
        self._mostrar_detalhe(self.venda_atual)

    def _mostrar_detalhe(self, venda):

        self.bt_cancelar.setEnabled(False)
        self.bt_devolver.setEnabled(False)

        if venda is None:
            self.venda_atual = None
            self.selo_detalhe.hide()
            self.lbl_detalhe.setText("Selecione uma venda")
            self.lbl_detalhe_info.setText("Clique numa venda da lista para ver os itens.")
            self.tabela_itens.setRowCount(0)
            return

        devolvido = {}
        for devolucao in self.devolucoes_atual:
            for item in devolucao["itens"]:
                devolvido[item["item_venda_id"]] = (
                    devolvido.get(item["item_venda_id"], 0) + item["quantidade"]
                )

        self.lbl_detalhe.setText(f"Venda #{venda['id']}")
        self.selo_detalhe.setText(_NOMES_STATUS.get(venda["status"], venda["status"]))
        self.selo_detalhe.definir_variante(_VARIANTE_STATUS.get(venda["status"], "alerta"))
        self.selo_detalhe.show()

        info = [
            datetime.fromisoformat(venda["data"]).strftime("%d/%m/%Y %H:%M"),
            f"Vendedora: {venda.get('usuario_nome') or '—'}",
            f"Cliente: {venda.get('cliente_nome') or '—'}",
            f"{_forma_da_venda(venda)} · {formatar_moeda(float(venda['valor_total']))}",
        ]
        if venda["status"] == "CANCELADA":
            info.append(
                f"Cancelada por {venda.get('cancelado_por_nome') or '—'}"
                + (f": {venda['motivo_cancelamento']}" if venda.get("motivo_cancelamento") else "")
            )
        total_devolvido = sum(float(d["valor_total"]) for d in self.devolucoes_atual)
        if total_devolvido:
            info.append(f"Devolvido: {formatar_moeda(total_devolvido)}")
        if not venda["itens"]:
            info.insert(1, "Lançada pela ficha da cliente (fiado)")
        self.lbl_detalhe_info.setText("\n".join(info))

        if not venda["itens"]:
            # venda lançada pela ficha da cliente (compra fiada a mão):
            # sem produto cadastrado, o que foi vendido está na descrição
            self.tabela_itens.setRowCount(1)
            for coluna, texto in enumerate([
                venda.get("observacao") or "Compra no fiado",
                "",
                formatar_moeda(float(venda["valor_total"])),
                "",
            ]):
                self.tabela_itens.setItem(0, coluna, QTableWidgetItem(texto))
        else:
            self.tabela_itens.setRowCount(len(venda["itens"]))

        for linha, item in enumerate(venda["itens"]):
            valores = [
                item.get("produto_nome") or f"#{item['produto_id']}",
                formatar_quantidade(item["quantidade"], item.get("unidade")),
                formatar_moeda(float(item["subtotal"])),
                str(devolvido.get(item["id"], 0) or ""),
            ]
            for coluna, texto in enumerate(valores):
                self.tabela_itens.setItem(linha, coluna, QTableWidgetItem(texto))

        finalizada = venda["status"] == "FINALIZADA"
        resta_devolver = any(
            item["quantidade"] > devolvido.get(item["id"], 0) for item in venda["itens"]
        )
        self.bt_devolver.setEnabled(finalizada and resta_devolver)
        self.bt_cancelar.setEnabled(finalizada and not self.devolucoes_atual)

    # ======================================
    # AÇÕES
    # ======================================

    def imprimir(self):
        vendas = self._vendas_filtradas()
        if not vendas:
            informar(self, "Imprimir", "Nenhuma venda nesse período.")
            return

        # só as vendas -- devolução/troca fica fora da impressão (pedido do usuário)
        relatorio = self._dados_relatorio(vendas)
        config_impressora = preferencias_service.carregar_impressora_termica()

        if not (config_impressora and config_impressora.get("ativa")):
            comprovante_service.imprimir(self._html_relatorio(relatorio), self)
            return

        # mesma termica de 80mm do cupom/fechamento; o nome da loja vem do
        # servidor (callbacks precisam ser metodos -- ver rodar_em_thread)
        self._impressao = (relatorio, config_impressora)
        rodar_em_thread(
            self, api.configuracoes,
            ao_sucesso=self._imprimir_na_termica, ao_erro=self._imprimir_na_termica_sem_loja,
        )

    def _imprimir_na_termica_sem_loja(self, _erro):
        self._imprimir_na_termica({})

    def _imprimir_na_termica(self, config_loja):
        relatorio, config_impressora = self._impressao
        ok, erro = impressora_termica_service.imprimir_relatorio_vendas(
            relatorio, config_loja or {}, config_impressora
        )
        if ok:
            return
        # se falhar, oferece a janela normal do Windows (igual fechar_caixa.py)
        resposta = perguntar(
            self, "Falha na impressora térmica",
            f"{erro}\n\nQuer tentar imprimir pela janela normal do Windows?", sim="Imprimir pelo Windows", nao="Não imprimir")
        if resposta == QMessageBox.Yes:
            comprovante_service.imprimir(self._html_relatorio(relatorio), self)

    def _dados_relatorio(self, vendas):
        """Vendas da lista (periodo + vendedora escolhidos) com os itens
        de cada uma e o total por forma de pagamento -- base do HTML e do
        cupom da termica."""

        inicio, fim = self._periodo()
        periodo = inicio.strftime("%d/%m/%Y")
        if fim != inicio:
            periodo += " a " + fim.strftime("%d/%m/%Y")

        por_forma = {}
        blocos = []
        for venda in vendas:
            cancelada = venda["status"] == "CANCELADA"
            forma = _forma_da_venda(venda)
            total = float(venda["valor_total"])
            if not cancelada:
                por_forma[forma] = por_forma.get(forma, 0) + total

            itens = [
                (
                    formatar_quantidade(item["quantidade"], item.get("unidade"))
                    + ("" if eh_fracionado(item.get("unidade")) else "x") + " "
                    + (item.get("produto_nome") or f"#{item.get('produto_id')}"),
                    float(item["subtotal"]),
                )
                for item in venda["itens"]
            ] or [(venda.get("observacao") or "Compra no fiado", total)]

            blocos.append({
                "titulo": f"#{venda['id']} " + _data_curta(venda["data"]),
                "cliente": venda.get("cliente_nome") or "—",
                "vendedora": venda.get("usuario_nome") or "—",
                "forma": forma,
                "total": total,
                "itens": itens,
                "cancelada": cancelada,
            })

        return {
            "periodo": periodo,
            "vendedora": self.filtro_vendedora.currentText(),
            "vendas": blocos,
            "por_forma": sorted(por_forma.items()),
            "quantidade": sum(1 for b in blocos if not b["cancelada"]),
            "total": sum(por_forma.values()),
        }

    def _html_relatorio(self, relatorio):

        linhas = []
        for venda in relatorio["vendas"]:
            riscado = "color:#999; text-decoration:line-through;" if venda["cancelada"] else ""
            linhas.append(
                f"<tr style='background:#f0f0f0; {riscado}'>"
                f"<td><b>{venda['titulo']}</b></td>"
                f"<td>{escape(venda['cliente'])}</td>"
                f"<td>{escape(venda['vendedora'])}</td>"
                f"<td>{venda['forma']}{' (CANCELADA)' if venda['cancelada'] else ''}</td>"
                f"<td align='right'><b>{formatar_moeda(venda['total'])}</b></td></tr>"
            )
            for texto, valor in venda["itens"]:
                linhas.append(
                    f"<tr style='{riscado}'><td colspan='4'>&nbsp;&nbsp;{escape(texto)}</td>"
                    f"<td align='right'>{formatar_moeda(valor)}</td></tr>"
                )

        resumo = "".join(
            f"<tr><td>{forma}</td><td align='right'>{formatar_moeda(total)}</td></tr>"
            for forma, total in relatorio["por_forma"]
        )

        return f"""
        <h2 style="text-align:center; margin-bottom:0;">Vendas — {relatorio['periodo']}</h2>
        <div style="text-align:center; color:#666;">{escape(relatorio['vendedora'])}</div>
        <hr>
        <table width="100%" border="1" cellspacing="0" cellpadding="4">
            <tr style="background:#ddd;">
                <th>Venda</th><th>Cliente</th><th>Vendedora</th><th>Pagamento</th><th>Total</th>
            </tr>
            {''.join(linhas)}
        </table>
        <h3>Total por forma de pagamento</h3>
        <table width="60%" cellspacing="4">
            {resumo}
            <tr><td><b>Total ({relatorio['quantidade']} vendas)</b></td>
                <td align="right"><b>{formatar_moeda(relatorio['total'])}</b></td></tr>
        </table>
        """

    def abrir_devolucao(self):

        venda = self.venda_atual
        if venda is None:
            return

        dialogo = DevolucaoDialog(venda, self.devolucoes_atual, parent=self)
        if dialogo.exec() != DevolucaoDialog.Accepted:
            return

        if dialogo.troca:
            cliente = (
                {"id": venda["cliente_id"], "nome": venda.get("cliente_nome")}
                if venda.get("cliente_id") else None
            )
            if dialogo.abateu_fiado:
                informar(
                    self,
                    "Troca",
                    f"{formatar_moeda(dialogo.valor_devolvido)} abatidos do fiado "
                    "da cliente. Agora lance a peça nova como uma venda normal.",
                )
            # abatido do fiado não vira crédito: a cliente ganharia duas vezes
            self.troca_iniciada.emit(
                0.0 if dialogo.abateu_fiado else dialogo.valor_devolvido, cliente
            )
        else:
            informar(
                self,
                "Devolução registrada",
                f"Devolução de {formatar_moeda(dialogo.valor_devolvido)} registrada. "
                + ("O valor foi abatido do fiado da cliente. " if dialogo.abateu_fiado else "")
                + "As peças voltaram para o estoque.",
            )

        self.carregar()

    def cancelar_venda_atual(self):

        venda = self.venda_atual
        if venda is None:
            return

        motivo, ok = QInputDialog.getText(
            self,
            "Cancelar venda",
            f"Cancelar a venda #{venda['id']} inteira? Todas as peças voltam "
            "para o estoque e o pagamento é estornado.\n\nMotivo:",
        )
        if not ok:
            return

        response = cancelar_venda(venda["id"], motivo.strip() or None)

        if response.status_code != 200:
            try:
                erro = response.json().get("detail") or response.text
            except Exception:
                erro = response.text
            QMessageBox.warning(self, "Cancelar venda", erro)
            return

        informar(self, "Cancelar venda", "Venda cancelada.")
        self.carregar()
