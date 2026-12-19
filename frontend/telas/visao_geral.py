from datetime import datetime, timedelta

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QLinearGradient, QPainterPath
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QFrame,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QComboBox,
)

from services.api import configuracoes
from services.venda_service import listar_vendas
from services.produto_service import listar_produtos
from services.conta_pagar_service import listar_contas_pagar
from services.caixa_service import listar_movimentacoes
from services.worker import rodar_em_thread, em_paralelo
from services import preferencias_service


def _buscar_dados_visao_geral():
    """Roda na worker thread -- as 4 chamadas que carregar() precisa.
    loja_id do terminal (nao None) pra nao misturar o resumo com a
    outra loja -- Visão Geral é um panorama desta loja, nao da rede.
    As 4 sao independentes, entao disparam em paralelo."""
    loja_id = preferencias_service.carregar_loja_id()
    return em_paralelo(
        (listar_vendas, loja_id, None, inicio_historico()),
        (listar_produtos,),
        (listar_contas_pagar, loja_id),
        (listar_movimentacoes, loja_id, inicio_historico()),
    )

from telas.relatorios import (
    PainelSecao,
    LinhaBarra,
    NOMES_FORMA_PAGAMENTO,
)
from design.seletor import Seletor
from design import tokens
from design.fonts import familia_titulo
from design.widgets import BotaoSecundario
from design.icons import icone
from utils.formatacao import formatar_moeda
from utils.periodo import inicio_historico, intervalo_mes, meses_anteriores


def _parse_data(texto):
    try:
        return datetime.fromisoformat(texto)
    except (ValueError, TypeError):
        return None


class GraficoDesempenho(QWidget):
    """Grafico de area simples desenhado a mao (QPainter) — sem
    depender do modulo QtCharts, pra nao arriscar mais um componente
    novo pra empacotar depois de tudo que ja deu trabalho no launcher."""

    def __init__(self):
        super().__init__()

        self.setMinimumHeight(220)
        self.pontos = []
        self.anterior = []
        self.rotulos = []

    def definir_dados(self, rotulos, valores, anterior=None):

        self.rotulos = rotulos
        self.pontos = valores
        self.anterior = anterior or []

        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        largura = self.width()
        altura = self.height()

        margem_esq = 60
        margem_dir = 20
        margem_topo = 16
        margem_baixo = 30

        area_largura = largura - margem_esq - margem_dir
        area_altura = altura - margem_topo - margem_baixo

        maior_valor = max(list(self.pontos) + list(self.anterior), default=0)

        if maior_valor <= 0:
            maior_valor = 1

        # linhas de grade horizontais
        pen_grade = QPen(QColor(tokens.BORDA))
        pen_grade.setWidth(1)
        painter.setPen(pen_grade)

        for i in range(5):
            y = margem_topo + area_altura * i / 4
            painter.drawLine(margem_esq, int(y), largura - margem_dir, int(y))

            valor_linha = maior_valor * (4 - i) / 4
            painter.setPen(QColor(tokens.TEXTO_TERCIARIO))
            painter.drawText(
                0, int(y) - 8, margem_esq - 8, 16,
                Qt.AlignRight | Qt.AlignVCenter,
                f"R${valor_linha:,.0f}".replace(",", "."),
            )
            painter.setPen(pen_grade)

        if not self.pontos or len(self.pontos) < 2:
            painter.end()
            return

        n = len(self.pontos)
        passo_x = area_largura / (n - 1)

        def coord(i, valor):
            x = margem_esq + i * passo_x
            y = margem_topo + area_altura * (
                1 - (valor / maior_valor)
            )
            return x, y

        caminho_area = QPainterPath()
        caminho_linha = QPainterPath()

        for i, valor in enumerate(self.pontos):

            x, y = coord(i, valor)

            if i == 0:
                caminho_area.moveTo(x, margem_topo + area_altura)
                caminho_area.lineTo(x, y)
                caminho_linha.moveTo(x, y)
            else:
                caminho_area.lineTo(x, y)
                caminho_linha.lineTo(x, y)

        ultimo_x, _ = coord(n - 1, self.pontos[-1])
        caminho_area.lineTo(ultimo_x, margem_topo + area_altura)
        caminho_area.closeSubpath()

        cor_area_inicio = QColor(tokens.PRIMARIA)
        cor_area_inicio.setAlpha(70)
        cor_area_fim = QColor(tokens.PRIMARIA)
        cor_area_fim.setAlpha(0)

        gradiente = QLinearGradient(0, margem_topo, 0, altura - margem_baixo)
        gradiente.setColorAt(0, cor_area_inicio)
        gradiente.setColorAt(1, cor_area_fim)

        painter.fillPath(caminho_area, gradiente)

        # período anterior: tracejado cinza, por posição (1º dia com 1º dia...)
        if len(self.anterior) == n:
            caminho_ant = QPainterPath()
            for i, valor in enumerate(self.anterior):
                x, y = coord(i, valor)
                caminho_ant.moveTo(x, y) if i == 0 else caminho_ant.lineTo(x, y)
            pen_ant = QPen(QColor(tokens.GRAFICO_NEUTRO))
            pen_ant.setWidth(2)
            pen_ant.setStyle(Qt.DashLine)
            painter.setPen(pen_ant)
            painter.drawPath(caminho_ant)

        pen_linha = QPen(QColor(tokens.PRIMARIA))
        pen_linha.setWidth(3)
        painter.setPen(pen_linha)
        painter.drawPath(caminho_linha)

        # ponto final em destaque
        ult_x, ult_y = coord(n - 1, self.pontos[-1])
        painter.setBrush(QColor(tokens.CARD))
        painter.drawEllipse(QPoint(int(ult_x), int(ult_y)), 5, 5)
        painter.setBrush(Qt.NoBrush)

        # eixo X (rotulos)
        painter.setPen(QColor(tokens.TEXTO_TERCIARIO))

        passo_rotulo = max(1, n // 8)

        for i, rotulo in enumerate(self.rotulos):
            if i % passo_rotulo != 0 and i != n - 1:
                continue
            x, _ = coord(i, self.pontos[i])
            painter.drawText(
                int(x) - 20, altura - margem_baixo + 6, 40, 18,
                Qt.AlignCenter,
                rotulo,
            )

        painter.end()


class CardMetrica(QFrame):

    def __init__(self, titulo):

        super().__init__()

        self.setObjectName("cardMetrica")
        self.setStyleSheet(
            f"QFrame#cardMetrica {{ background:{tokens.CARD}; border:1px solid {tokens.BORDA};"
            f" border-radius:{tokens.RADIUS_LG}px; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(2)

        lbl_titulo = QLabel(titulo)
        lbl_titulo.setStyleSheet(
            f"background:transparent; border:none; font-size:{tokens.TAMANHO_SM}px; "
            f"font-weight:700; color:{tokens.TEXTO_SECUNDARIO};"
        )

        self.lbl_valor = QLabel("R$ 0,00")
        self.lbl_valor.setStyleSheet(
            f"background:transparent; border:none; font-size:28px; "
            f"font-weight:700; color:{tokens.TEXTO};"
        )

        self.lbl_variacao = QLabel("")
        self.lbl_variacao.setStyleSheet(
            f"background:transparent; border:none; font-size:{tokens.TAMANHO_XS}px; "
            "font-weight:700;"
        )

        layout.addWidget(lbl_titulo)
        layout.addWidget(self.lbl_valor)
        layout.addWidget(self.lbl_variacao)

    def atualizar(self, valor_texto, variacao_percentual=None):

        self.lbl_valor.setText(valor_texto)

        if variacao_percentual is None:
            self.lbl_variacao.setText("")
            return

        seta = "▲" if variacao_percentual >= 0 else "▼"
        cor = tokens.SUCESSO if variacao_percentual >= 0 else tokens.ERRO

        self.lbl_variacao.setStyleSheet(
            f"background:transparent; border:none; font-size:12px; "
            f"font-weight:bold; color:{cor};"
        )
        self.lbl_variacao.setText(
            f"{seta} {abs(variacao_percentual):.1f}% sobre o período anterior"
        )


class VisaoGeral(QWidget):

    voltar = Signal()

    PERIODOS = [
        "Hoje",
        "Ontem",
        "Últimos 7 dias",
        "Este mês",
        "Mês anterior",
    ]

    def __init__(self):
        super().__init__()

        self.vendas = []
        self.produtos = []
        self.contas_pagar = []
        self.movimentos_caixa = []
        self.filtro_periodo = "Hoje"
        self._carregando = False

        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"background:{tokens.FUNDO};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        # ======================
        # CABEÇALHO
        # ======================

        cabecalho = QHBoxLayout()

        self.bt_voltar = QPushButton()
        self.bt_voltar.setFixedSize(36, 36)
        self.bt_voltar.setCursor(Qt.PointingHandCursor)
        self.bt_voltar.setIcon(icone("chevron-left", cor=tokens.TEXTO_SECUNDARIO, tamanho=18))
        self.bt_voltar.setToolTip("Voltar")
        self.bt_voltar.setAccessibleName("Voltar")
        self.bt_voltar.setStyleSheet(f"""
            QPushButton {{
                background:{tokens.CARD}; border:1px solid {tokens.BORDA};
                border-radius:{tokens.RADIUS_SM}px;
            }}
            QPushButton:hover {{ background:{tokens.FUNDO}; }}
        """)
        self.bt_voltar.clicked.connect(self.voltar.emit)

        col_titulo = QVBoxLayout()
        col_titulo.setSpacing(0)

        config = configuracoes()
        nome_loja = config.get("nome_loja") or "Vertex ERP"

        titulo = QLabel(nome_loja)
        titulo.setStyleSheet(
            f"background:transparent; font-size:{tokens.TAMANHO_XXL}px; font-family:'{familia_titulo()}'; "
            f"font-weight:700; color:{tokens.TEXTO};"
        )

        subtitulo = QLabel("Visão geral · como a loja está indo")
        subtitulo.setStyleSheet(
            f"background:transparent; font-size:{tokens.TAMANHO_MD}px; "
            f"color:{tokens.TEXTO_SECUNDARIO};"
        )

        col_titulo.addWidget(titulo)
        col_titulo.addWidget(subtitulo)

        cabecalho.addWidget(self.bt_voltar)
        cabecalho.addSpacing(12)
        cabecalho.addLayout(col_titulo)
        cabecalho.addStretch()

        bt_atualizar = QPushButton()
        bt_atualizar.setToolTip("Atualizar")
        bt_atualizar.setIcon(icone("refresh-cw", cor=tokens.TEXTO, tamanho=18))
        bt_atualizar.setFixedSize(38, 38)
        bt_atualizar.setCursor(Qt.PointingHandCursor)
        bt_atualizar.setStyleSheet(f"""
            QPushButton {{
                background:{tokens.CARD};
                color:{tokens.TEXTO};
                border:1px solid {tokens.BORDA};
                border-radius:8px;
                font-size:17px;
            }}
            QPushButton:hover {{
                border:1px solid {tokens.TEXTO_TERCIARIO};
            }}
        """)
        bt_atualizar.clicked.connect(self.carregar)

        bt_imprimir = BotaoSecundario("Imprimir BI", icone_nome="printer")

        cabecalho.addWidget(bt_atualizar)
        cabecalho.addSpacing(8)
        cabecalho.addWidget(bt_imprimir)

        layout.addLayout(cabecalho)

        # ======================
        # AREA ROLAVEL (todo o resto da pagina) -- so o cabecalho acima
        # fica fixo.
        # ======================

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
        )

        conteudo = QWidget()
        conteudo.setStyleSheet("background:transparent;")

        conteudo_layout = QVBoxLayout(conteudo)
        conteudo_layout.setContentsMargins(0, 0, 0, 0)
        conteudo_layout.setSpacing(16)

        scroll.setWidget(conteudo)
        layout.addWidget(scroll, stretch=1)

        # ======================
        # FILTRO DE PERÍODO
        # ======================

        filtro_layout = QHBoxLayout()
        filtro_layout.setSpacing(8)

        self.botoes_periodo = {}

        for periodo in self.PERIODOS:

            botao = QPushButton(periodo)
            botao.setCheckable(True)
            botao.setCursor(Qt.PointingHandCursor)
            botao.setMinimumHeight(34)
            botao.setStyleSheet(f"""
                QPushButton {{
                    background:{tokens.CARD};
                    color:{tokens.TEXTO_SECUNDARIO};
                    border:1px solid {tokens.BORDA};
                    border-radius:17px;
                    padding:0 16px;
                    font-size:{tokens.TAMANHO_SM}px;
                    font-weight:700;
                }}
                QPushButton:hover {{ background:{tokens.FUNDO}; }}
                QPushButton:checked {{
                    background:{tokens.PRIMARIA_CLARA};
                    color:{tokens.PRIMARIA};
                    border:1px solid {tokens.PRIMARIA_CLARA};
                    font-weight:700;
                }}
            """)
            botao.clicked.connect(
                lambda _checked, p=periodo: self._selecionar_periodo(p)
            )

            self.botoes_periodo[periodo] = botao
            filtro_layout.addWidget(botao)

        # meses fechados mais antigos ("Agosto/2026"...)
        self.combo_outro_mes = Seletor()
        self.combo_outro_mes.addItem("Outro mês…")
        self.combo_outro_mes.addItems(meses_anteriores())
        self.combo_outro_mes.setMinimumHeight(34)
        self.combo_outro_mes.currentIndexChanged.connect(
            lambda i: i > 0 and self._selecionar_periodo(self.combo_outro_mes.currentText())
        )
        filtro_layout.addWidget(self.combo_outro_mes)

        filtro_layout.addStretch()

        conteudo_layout.addLayout(filtro_layout)

        self.botoes_periodo["Hoje"].setChecked(True)

        # ======================
        # BARRA ESCURA DE MÉTRICAS
        # ======================

        metricas_layout = QHBoxLayout()
        metricas_layout.setSpacing(16)

        self.card_faturamento = CardMetrica("Faturamento")
        self.card_lucro = CardMetrica("Lucro líquido (estimado)")
        self.card_despesas = CardMetrica("Despesas e saídas")
        self.card_ticket = CardMetrica("Ticket médio")

        for card in (self.card_faturamento, self.card_lucro,
                     self.card_despesas, self.card_ticket):
            metricas_layout.addWidget(card, 1)

        conteudo_layout.addLayout(metricas_layout)

        # ======================
        # GRÁFICO DE DESEMPENHO
        # ======================

        self.painel_grafico = PainelSecao(
            "📈", "Desempenho de vendas"
        )
        legenda = QLabel("Linha cheia: este período  ·  tracejada: período anterior")
        legenda.setStyleSheet(
            f"background:transparent; border:none; font-size:{tokens.TAMANHO_XS}px;"
            f" color:{tokens.TEXTO_TERCIARIO};"
        )
        self.painel_grafico.corpo.addWidget(legenda)
        self.grafico = GraficoDesempenho()
        self.painel_grafico.corpo.addWidget(self.grafico)

        conteudo_layout.addWidget(self.painel_grafico)

        # ======================
        # ÚLTIMAS TRANSAÇÕES
        # ======================

        self.painel_transacoes = PainelSecao(
            "🛒", "Últimas transações"
        )

        self.tabela_transacoes = QTableWidget()
        self.tabela_transacoes.setColumnCount(4)
        self.tabela_transacoes.setHorizontalHeaderLabels([
            "Hora", "ID Venda", "Pagamento", "Total bruto",
        ])
        self.tabela_transacoes.verticalHeader().setDefaultSectionSize(40)
        self.tabela_transacoes.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        self.tabela_transacoes.setSelectionMode(QTableWidget.NoSelection)
        self.tabela_transacoes.setEditTriggers(
            QTableWidget.NoEditTriggers
        )
        self.tabela_transacoes.verticalHeader().setVisible(False)
        self.tabela_transacoes.setShowGrid(False)
        self.tabela_transacoes.setFocusPolicy(Qt.NoFocus)
        self.tabela_transacoes.setMinimumHeight(320)
        self.tabela_transacoes.setMaximumHeight(320)
        self.tabela_transacoes.setStyleSheet(f"""
            QTableWidget {{
                border:none;
                color:{tokens.TEXTO};
                background:{tokens.CARD};
            }}
            QHeaderView::section {{
                background:{tokens.CARD};
                color:{tokens.TEXTO_TERCIARIO};
                font-weight:bold;
                font-size:12px;
                padding:6px;
                border:none;
                border-bottom:1px solid {tokens.BORDA};
            }}
        """)

        self.painel_transacoes.corpo.addWidget(self.tabela_transacoes)

        self.lbl_transacoes_vazio = QLabel(
            "Nenhuma venda registrada no período selecionado."
        )
        self.lbl_transacoes_vazio.setAlignment(Qt.AlignCenter)
        self.lbl_transacoes_vazio.setStyleSheet(
            f"color:{tokens.TEXTO_TERCIARIO}; font-size:12px; background:transparent; "
            f"border:none; padding:20px;"
        )
        self.lbl_transacoes_vazio.setVisible(False)
        self.painel_transacoes.corpo.addWidget(self.lbl_transacoes_vazio)

        conteudo_layout.addWidget(self.painel_transacoes)

        # ======================
        # TOP PRODUTOS + MAPA DE HORÁRIOS
        # ======================

        linha_inferior = QHBoxLayout()
        linha_inferior.setSpacing(16)

        self.painel_top_produtos = PainelSecao(
            "🛒", "Top Produtos (Mais Vendidos)"
        )
        self.painel_mapa_horarios = PainelSecao(
            "🕐", "Mapa de horários"
        )

        linha_inferior.addWidget(self.painel_top_produtos, stretch=1)
        linha_inferior.addWidget(self.painel_mapa_horarios, stretch=1)

        conteudo_layout.addLayout(linha_inferior)
        conteudo_layout.addStretch()

    # ==========================================
    # PERÍODO
    # ==========================================

    def _selecionar_periodo(self, periodo):

        self.filtro_periodo = periodo

        for nome, botao in self.botoes_periodo.items():
            botao.setChecked(nome == periodo)
        if periodo in self.botoes_periodo:
            self.combo_outro_mes.blockSignals(True)
            self.combo_outro_mes.setCurrentIndex(0)
            self.combo_outro_mes.blockSignals(False)

        self._atualizar_tudo()

    def _limites_periodo(self, periodo, hoje):

        if periodo == "Hoje":
            return hoje, hoje
        if periodo == "Ontem":
            d = hoje - timedelta(days=1)
            return d, d
        if periodo == "Últimos 7 dias":
            return hoje - timedelta(days=6), hoje
        if periodo == "Este mês":
            return hoje.replace(day=1), hoje
        if periodo == "Mês anterior":
            fim = hoje.replace(day=1) - timedelta(days=1)
            return fim.replace(day=1), fim

        return intervalo_mes(periodo) or (hoje, hoje)

    def _periodo_anterior_equivalente(self, inicio, fim):

        duracao = (fim - inicio).days + 1

        fim_anterior = inicio - timedelta(days=1)
        inicio_anterior = fim_anterior - timedelta(days=duracao - 1)

        return inicio_anterior, fim_anterior

    def _vendas_no_periodo(self, inicio, fim):

        resultado = []

        for venda in self.vendas:

            if venda.get("status") == "CANCELADA":
                continue

            data = _parse_data(venda.get("data", ""))

            if data is None:
                continue

            if inicio <= data.date() <= fim:
                resultado.append(venda)

        return resultado

    def _despesas_no_periodo(self, inicio, fim):

        total = 0.0

        for conta in self.contas_pagar:

            if conta.get("status") != "PAGO":
                continue

            data_pagamento = _parse_data(conta.get("data_pagamento", ""))

            if data_pagamento is None:
                continue

            if inicio <= data_pagamento.date() <= fim:
                total += float(conta.get("valor", 0))

        for movimento in self.movimentos_caixa:

            if movimento.get("tipo") != "SANGRIA":
                continue

            data = _parse_data(movimento.get("data", ""))

            if data is None:
                continue

            if inicio <= data.date() <= fim:
                total += abs(float(movimento.get("valor", 0)))

        return total

    def _custo_produtos_vendidos(self, vendas_periodo):

        """None se algum produto vendido nao tem custo cadastrado -- com
        custo 0 o "lucro" viraria o faturamento."""

        custos_por_produto = {
            p["id"]: float(p.get("preco_custo", 0) or 0)
            for p in self.produtos
        }

        total = 0.0

        for venda in vendas_periodo:
            for item in venda.get("itens", []):
                custo_unit = custos_por_produto.get(
                    item.get("produto_id"), 0
                )
                if not custo_unit:
                    return None
                total += custo_unit * item.get("quantidade", 0)

        return total

    # ==========================================
    # CARREGAMENTO
    # ==========================================

    def carregar(self):

        if self._carregando:
            return
        self._carregando = True

        rodar_em_thread(
            self,
            _buscar_dados_visao_geral,
            ao_sucesso=self._ao_carregar_sucesso,
            ao_erro=self._ao_carregar_erro,
            ao_finalizar=self._ao_carregar_finalizado,
        )

    def _ao_carregar_sucesso(self, resultado):
        # nada mudou (e o dia é o mesmo): não recalcula nem redesenha tudo
        chave = (resultado, datetime.now().date())
        if chave == getattr(self, "_ultima_carga", None):
            return
        self._ultima_carga = chave
        self.vendas, self.produtos, self.contas_pagar, self.movimentos_caixa = resultado
        self._atualizar_tudo()

    def _ao_carregar_erro(self, erro):
        QMessageBox.critical(
            self, "Erro", f"Não foi possível carregar a visão geral.\n{erro}"
        )

    def _ao_carregar_finalizado(self):
        self._carregando = False

    def _atualizar_tudo(self):

        hoje = datetime.now().date()
        inicio, fim = self._limites_periodo(self.filtro_periodo, hoje)
        inicio_ant, fim_ant = self._periodo_anterior_equivalente(
            inicio, fim
        )

        vendas_periodo = self._vendas_no_periodo(inicio, fim)
        vendas_periodo_ant = self._vendas_no_periodo(inicio_ant, fim_ant)

        faturamento = sum(
            float(v.get("valor_total", 0)) for v in vendas_periodo
        )
        faturamento_ant = sum(
            float(v.get("valor_total", 0)) for v in vendas_periodo_ant
        )

        volume = len(vendas_periodo)
        ticket_medio = faturamento / volume if volume else 0

        volume_ant = len(vendas_periodo_ant)
        ticket_medio_ant = (
            faturamento_ant / volume_ant if volume_ant else 0
        )

        despesas = self._despesas_no_periodo(inicio, fim)
        despesas_ant = self._despesas_no_periodo(inicio_ant, fim_ant)

        custo_produtos = self._custo_produtos_vendidos(vendas_periodo)
        custo_produtos_ant = self._custo_produtos_vendidos(
            vendas_periodo_ant
        )

        lucro = (
            None if custo_produtos is None
            else faturamento - custo_produtos - despesas
        )
        lucro_ant = (
            None if custo_produtos_ant is None
            else faturamento_ant - custo_produtos_ant - despesas_ant
        )

        def variacao(atual, anterior):
            if anterior == 0:
                return None if atual == 0 else 100.0
            return ((atual - anterior) / anterior) * 100

        self.card_faturamento.atualizar(
            formatar_moeda(faturamento),
            variacao(faturamento, faturamento_ant),
        )
        self.card_lucro.atualizar(
            "— (sem custo)" if lucro is None else formatar_moeda(lucro),
            None if lucro is None or lucro_ant is None
            else variacao(lucro, lucro_ant),
        )
        self.card_despesas.atualizar(
            formatar_moeda(despesas),
            variacao(despesas, despesas_ant),
        )
        self.card_ticket.atualizar(
            formatar_moeda(ticket_medio),
            variacao(ticket_medio, ticket_medio_ant),
        )

        self._atualizar_grafico(
            vendas_periodo, inicio, fim, vendas_periodo_ant, inicio_ant, fim_ant)
        self._atualizar_transacoes(vendas_periodo)
        self._atualizar_top_produtos(vendas_periodo)
        self._atualizar_mapa_horarios(vendas_periodo)

    @staticmethod
    def _totais_do_periodo(vendas, inicio, fim):
        """(rótulos, totais): por hora se o período é 1 dia, senão por dia."""

        dias_no_periodo = (fim - inicio).days + 1

        if dias_no_periodo <= 1:
            totais = [0.0] * 24
            for venda in vendas:
                data = _parse_data(venda.get("data", ""))
                if data:
                    totais[data.hour] += float(venda.get("valor_total", 0))
            return [f"{h:02d}h" for h in range(24)], totais

        totais_por_dia = {}
        dia = inicio
        while dia <= fim:
            totais_por_dia[dia] = 0.0
            dia += timedelta(days=1)

        for venda in vendas:
            data = _parse_data(venda.get("data", ""))
            if data and data.date() in totais_por_dia:
                totais_por_dia[data.date()] += float(venda.get("valor_total", 0))

        return [d.strftime("%d/%m") for d in totais_por_dia], list(totais_por_dia.values())

    def _atualizar_grafico(self, vendas_periodo, inicio, fim, vendas_ant=None, inicio_ant=None, fim_ant=None):

        rotulos, totais = self._totais_do_periodo(vendas_periodo, inicio, fim)
        anterior = None
        if vendas_ant is not None:
            anterior = self._totais_do_periodo(vendas_ant, inicio_ant, fim_ant)[1]

        self.grafico.definir_dados(rotulos, totais, anterior)

    def _atualizar_transacoes(self, vendas_periodo):

        vendas_ordenadas = sorted(
            vendas_periodo,
            key=lambda v: v.get("data", ""),
            reverse=True,
        )[:10]

        self.tabela_transacoes.setRowCount(0)

        for venda in vendas_ordenadas:

            linha = self.tabela_transacoes.rowCount()
            self.tabela_transacoes.insertRow(linha)

            data = _parse_data(venda.get("data", ""))
            hora_texto = data.strftime("%H:%M") if data else "—"

            forma = venda.get("forma_pagamento", "DINHEIRO")
            forma_texto = NOMES_FORMA_PAGAMENTO.get(forma, forma)

            forma_2 = venda.get("forma_pagamento_2")
            if forma_2:
                forma_texto += (
                    f" + {NOMES_FORMA_PAGAMENTO.get(forma_2, forma_2)}"
                )

            self.tabela_transacoes.setItem(
                linha, 0, QTableWidgetItem(hora_texto)
            )
            self.tabela_transacoes.setItem(
                linha, 1, QTableWidgetItem(f"#{venda.get('id')}")
            )
            self.tabela_transacoes.setItem(
                linha, 2, QTableWidgetItem(forma_texto)
            )
            self.tabela_transacoes.setItem(
                linha, 3,
                QTableWidgetItem(
                    formatar_moeda(venda.get("valor_total", 0))
                ),
            )

        self.tabela_transacoes.setVisible(bool(vendas_ordenadas))
        self.lbl_transacoes_vazio.setVisible(not vendas_ordenadas)

    def _atualizar_top_produtos(self, vendas_periodo):

        self.painel_top_produtos.limpar_corpo()

        nomes_produto = {p["id"]: p["nome"] for p in self.produtos}

        totais_por_produto = {}

        for venda in vendas_periodo:
            for item in venda.get("itens", []):
                produto_id = item.get("produto_id")
                totais_por_produto[produto_id] = (
                    totais_por_produto.get(produto_id, 0)
                    + item.get("quantidade", 0)
                )

        if not totais_por_produto:
            self.painel_top_produtos.adicionar_vazio(
                "Nenhuma venda no período selecionado."
            )
            return

        ranking = sorted(
            totais_por_produto.items(),
            key=lambda item: item[1],
            reverse=True,
        )[:5]

        maior_qtd = ranking[0][1] if ranking else 1

        for produto_id, quantidade in ranking:

            nome = nomes_produto.get(produto_id, "Produto removido")
            percentual = (quantidade / maior_qtd) * 100

            linha = LinhaBarra(
                nome,
                None,
                f"{quantidade} vendas",
                percentual,
                tokens.PRIMARIA,
            )

            self.painel_top_produtos.corpo.addWidget(linha)

    def _atualizar_mapa_horarios(self, vendas_periodo):

        self.painel_mapa_horarios.limpar_corpo()

        if not vendas_periodo:
            self.painel_mapa_horarios.adicionar_vazio(
                "Nenhuma venda no período selecionado."
            )
            return

        contagem = {"Manhã (06h-12h)": 0, "Tarde (12h-18h)": 0, "Noite (18h-24h)": 0}

        for venda in vendas_periodo:

            data = _parse_data(venda.get("data", ""))

            if not data:
                continue

            if 6 <= data.hour < 12:
                contagem["Manhã (06h-12h)"] += 1
            elif 12 <= data.hour < 18:
                contagem["Tarde (12h-18h)"] += 1
            else:
                contagem["Noite (18h-24h)"] += 1

        total = sum(contagem.values()) or 1

        for rotulo, quantidade in contagem.items():

            percentual = (quantidade / total) * 100

            linha = LinhaBarra(
                rotulo,
                None,
                f"{percentual:.0f}%",
                percentual,
                tokens.ALERTA,
            )

            self.painel_mapa_horarios.corpo.addWidget(linha)
