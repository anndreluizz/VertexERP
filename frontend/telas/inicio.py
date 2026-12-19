"""Início do Vertex 2.0 (igual ao protótipo aprovado em 05/11/2026):
saudação, "Para fazer hoje", 4 números do dia, vendas por hora (hoje x
média do mesmo dia da semana) e os mais vendidos de hoje. Substitui o
antigo Dashboard, com os mesmos dados (nenhum endpoint novo)."""
from calendar import monthrange
from datetime import date, datetime, timedelta
from math import ceil

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from design import tokens
from design.animations import contar, fade_in
from utils.acessibilidade import movimento_reduzido
from design.fonts import familia_titulo, fonte
from design.privacidade import mascarar, privacidade
from services.api import dashboard, me, usuario_tem_permissao
from services.caixa_service import caixa_aberto
from services.cliente_service import listar_clientes
from services.conta_pagar_service import listar_contas_pagar
from services.movimento_fiado_service import listar_movimentos
from services.produto_service import listar_produtos
from services.venda_service import listar_vendas
from services.worker import em_paralelo, rodar_em_thread
from services import preferencias_service
from telas.para_fazer_hoje import ParaFazerHoje, tarefas_do_dia
from utils.formatacao import formatar_moeda
from utils.periodo import inicio_historico

DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
DIAS_TITULO = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
HORAS = list(range(8, 20))  # 8h..19h -- horario da loja
SEMANAS_MEDIA = 4


def _quando(texto):
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "")[:19])
    except (TypeError, ValueError):
        return None


def _com_fallback(func, *args):
    try:
        return func(*args)
    except Exception:
        return []


def _buscar_dados_inicio():
    """Worker thread: as mesmas chamadas do antigo Dashboard + caixa."""
    loja_id = preferencias_service.carregar_loja_id()
    return em_paralelo(
        (me,),
        (dashboard,),
        (listar_vendas, loja_id, None, inicio_historico()),
        (listar_produtos,),
        (_com_fallback, listar_contas_pagar, loja_id),
        (_com_fallback, listar_clientes),
        (_com_fallback, listar_movimentos),
        (_com_fallback, caixa_aberto),
    )


def resumo_inicio(vendas, dados, movimentos_fiado, produtos_por_id, hoje=None, hora_atual=None):
    """Tudo que a tela mostra, calculado de uma vez (testavel sem Qt)."""
    hoje = hoje or date.today()
    if hora_atual is None:
        hora_atual = datetime.now().hour if hoje == date.today() else 23
    finalizadas = [v for v in vendas if v.get("status") == "FINALIZADA"]

    por_dia, qtd_dia = {}, {}
    for v in finalizadas:
        quando = _quando(v.get("data"))
        if quando:
            por_dia[quando.date()] = por_dia.get(quando.date(), 0.0) + float(v.get("valor_total") or 0)
            qtd_dia[quando.date()] = qtd_dia.get(quando.date(), 0) + 1

    vendas_hoje = float(dados.get("vendas_hoje", por_dia.get(hoje, 0)) or 0)
    qtd_hoje = int(dados.get("vendas_hoje_qtd", qtd_dia.get(hoje, 0)) or 0)

    semana_passada = hoje - timedelta(days=7)
    # compara "ate agora" com o MESMO trecho do dia passado: o dia inteiro da
    # semana passada contra o hoje parcial sempre parecia queda de manha
    anterior = sum(
        float(v.get("valor_total") or 0) for v in finalizadas
        if (q := _quando(v.get("data"))) and q.date() == semana_passada and q.hour <= hora_atual
    )
    nota_vendas = f"{qtd_hoje} {'venda' if qtd_hoje == 1 else 'vendas'}"
    cor_vendas = tokens.TEXTO_SECUNDARIO
    if anterior > 0.009:
        variacao = (vendas_hoje - anterior) / anterior * 100
        trecho = f" até as {hora_atual}h" if hora_atual < 23 else ""
        nota_vendas += f" · {variacao:+.0f}% que {DIAS[semana_passada.weekday()]} passada{trecho}"
        cor_vendas = tokens.SUCESSO if variacao >= 0 else tokens.ERRO

    mes = [d for d in por_dia if d.year == hoje.year and d.month == hoje.month]
    total_mes = sum(por_dia[d] for d in mes)
    qtd_mes = sum(qtd_dia[d] for d in mes)
    ticket = vendas_hoje / qtd_hoje if qtd_hoje else 0.0
    ticket_mes = total_mes / qtd_mes if qtd_mes else 0.0

    # mes e ano pro cartao de destaque (mesmos dados, so' agrupados de outro jeito)
    mes_anterior = hoje.replace(day=1) - timedelta(days=1)
    anterior_mes = sum(v for d, v in por_dia.items()
                       if (d.year, d.month) == (mes_anterior.year, mes_anterior.month) and d.day <= hoje.day)
    nota_mes = f"{qtd_mes} {'venda' if qtd_mes == 1 else 'vendas'}"
    if anterior_mes > 0.009:
        nota_mes += (f" · {(total_mes - anterior_mes) / anterior_mes * 100:+.0f}% que "
                     f"{MESES[mes_anterior.month - 1]} até o dia {hoje.day}")
    por_mes = {}
    for d, v in por_dia.items():
        if d.year == hoje.year:
            por_mes[d.month] = por_mes.get(d.month, 0.0) + v
    qtd_ano = sum(q for d, q in qtd_dia.items() if d.year == hoje.year)

    pagamentos_hoje = [
        m for m in movimentos_fiado
        if m.get("tipo") == "PAGAMENTO" and (_quando(m.get("data")) or datetime.min).date() == hoje
    ]
    recebido = sum(float(m.get("valor") or 0) for m in pagamentos_hoje)

    # vendas por hora: hoje x media das ultimas 4 do mesmo dia da semana
    hora_hoje = {h: 0.0 for h in HORAS}
    hora_media = {h: 0.0 for h in HORAS}
    dias_media = {hoje - timedelta(days=7 * k) for k in range(1, SEMANAS_MEDIA + 1)}
    top = {}
    for v in finalizadas:
        quando = _quando(v.get("data"))
        if not quando or quando.hour not in hora_hoje:
            continue
        valor = float(v.get("valor_total") or 0)
        if quando.date() == hoje:
            hora_hoje[quando.hour] += valor
            for item in v.get("itens", []):
                pid = item.get("produto_id")
                top[pid] = top.get(pid, 0) + float(item.get("quantidade") or 0)
        elif quando.date() in dias_media:
            hora_media[quando.hour] += valor / SEMANAS_MEDIA

    mais_vendidos = [
        ((produtos_por_id.get(pid) or {}).get("nome") or f"Produto #{pid}", qtd, pid)
        for pid, qtd in sorted(top.items(), key=lambda kv: -kv[1])[:5]
    ]
    # nomes repetidos (ex.: dois "CAMISA" de precos diferentes): sufixo com o codigo
    nomes = [n for n, _, _ in mais_vendidos]
    mais_vendidos = [
        (f"{n} · {(produtos_por_id.get(pid) or {}).get('codigo') or pid}" if nomes.count(n) > 1 else n, qtd)
        for n, qtd, pid in mais_vendidos
    ]

    return {
        "vendas_hoje": vendas_hoje, "nota_vendas": nota_vendas, "cor_vendas": cor_vendas,
        "ticket": ticket, "ticket_mes": ticket_mes,
        "caixa": float(dados.get("saldo_caixa", 0) or 0),
        "recebido_fiado": recebido, "pagamentos_fiado": len(pagamentos_hoje),
        "horas": [(h, hora_hoje[h], hora_media[h]) for h in HORAS],
        "mais_vendidos": mais_vendidos,
        "dia_semana": DIAS[hoje.weekday()],
        "mes": {"total": total_mes, "nota": nota_mes, "destaque": hoje.day - 1,
                "barras": [(str(d), por_dia.get(date(hoje.year, hoje.month, d), 0.0))
                           for d in range(1, monthrange(hoje.year, hoje.month)[1] + 1)]},
        "ano": {"total": sum(por_mes.values()), "destaque": hoje.month - 1,
                "nota": f"{qtd_ano} {'venda' if qtd_ano == 1 else 'vendas'} em {hoje.year}",
                "barras": [(MESES[m - 1][:3], por_mes.get(m, 0.0)) for m in range(1, 13)]},
    }


def modo_destaque(r, modo):
    """O que o cartao de destaque mostra em cada periodo: total, nota e barras
    (rotulo, valor, comparativo ou None). `destaque` = barra em evidencia."""
    if modo == "hoje":
        return {"total": r["vendas_hoje"], "nota": r["nota_vendas"], "destaque": None,
                "barras": [(f"{h}h", v, m) for h, v, m in r["horas"]]}
    d = r[modo]
    return {**d, "barras": [(rot, v, None) for rot, v in d["barras"]]}


def _cartao(nome):
    frame = QFrame()
    frame.setObjectName(nome)
    frame.setStyleSheet(f"""
        QFrame#{nome} {{ background:{tokens.CARD}; border:1px solid {tokens.BORDA};
                         border-radius:{tokens.RADIUS_LG}px; }}
    """)
    return frame


def _rotulo(texto, tamanho, cor, peso=400, titulo=False):
    lbl = QLabel(texto)
    familia = f"font-family:'{familia_titulo()}';" if titulo else ""
    lbl.setStyleSheet(f"background:transparent; border:none; color:{cor}; "
                      f"font-size:{tamanho}px; font-weight:{peso}; {familia}")
    return lbl


class _Numero(QFrame):
    """Cartao de numero do dia: rotulo, valor grande (conta ate' o valor)
    e uma nota colorida embaixo."""

    def __init__(self, rotulo):
        super().__init__()
        self.setObjectName("numeroInicio")
        self.setStyleSheet(f"""
            QFrame#numeroInicio {{ background:{tokens.CARD}; border:1px solid {tokens.BORDA};
                                   border-radius:{tokens.RADIUS_LG}px; }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        layout.addWidget(_rotulo(rotulo, tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO, 600))
        self.lbl_valor = _rotulo("—", 28, tokens.TEXTO, 700, titulo=True)
        layout.addWidget(self.lbl_valor)
        self.lbl_nota = _rotulo("", tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        self.lbl_nota.setWordWrap(True)
        layout.addWidget(self.lbl_nota)

    def definir(self, valor, nota, cor_nota=None):
        contar(self.lbl_valor, valor)
        privacidade.definir_texto(self.lbl_nota, nota)
        self.lbl_nota.setStyleSheet(
            f"background:transparent; border:none; color:{cor_nota or tokens.TEXTO_SECUNDARIO}; "
            f"font-size:{tokens.TAMANHO_MD}px;"
        )


def _sobre_cor(alfa):
    """Cor do texto sobre o cartao cheio (branco no claro) com transparencia."""
    cor = QColor(tokens.TEXTO_SOBRE_COR)
    cor.setAlpha(alfa)
    return cor


def _rgba(alfa):
    cor = _sobre_cor(alfa)
    return f"rgba({cor.red()},{cor.green()},{cor.blue()},{cor.alpha()})"


class Barras(QWidget):
    """Barras do cartao de destaque, desenhadas sobre a cor primaria.
    barras = [(rotulo, valor, comparativo ou None)]. Com comparativo: duas por
    grupo (media ao lado de hoje). Sem: uma por grupo, `destaque` inteira e as
    outras mais claras."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self._barras = []
        self._destaque = None
        self.setAccessibleName("Gráfico de vendas")

    def definir(self, barras, destaque=None):
        self._barras, self._destaque = barras, destaque
        self.update()

    def paintEvent(self, _evento):
        n = len(self._barras)
        if not n:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = self.height() - 26
        maior = max([max(v, c or 0) for _, v, c in self._barras] + [0.01])
        grupo = self.width() / n
        duplas = any(c is not None for _, _, c in self._barras)
        largura = min(18.0, grupo * 0.32) if duplas else min(24.0, grupo * 0.6)
        passo = ceil(n / 12)  # no maximo 12 rotulos no eixo
        p.setFont(QFont(fonte(tokens.TAMANHO_SM)))
        p.setPen(_sobre_cor(70))
        p.drawLine(0, area, self.width(), area)
        for i, (rotulo, valor, comparativo) in enumerate(self._barras):
            centro = grupo * i + grupo / 2
            if duplas:
                series = ((-largura - 1.5, comparativo or 0, 110), (1.5, valor, 255))
            else:
                forte = self._destaque is None or i == self._destaque
                series = ((-largura / 2, valor, 255 if forte else 120),)
            for deslocamento, v, alfa in series:
                h = (area - 6) * v / maior
                if h > 0:
                    p.setPen(Qt.NoPen)
                    p.setBrush(_sobre_cor(alfa))
                    p.drawRoundedRect(QRectF(centro + deslocamento, area - h, largura, h), 4, 4)
            if i % passo == 0:
                p.setPen(_sobre_cor(210))
                p.drawText(QRectF(centro - grupo * passo / 2, area + 4, grupo * passo, 22),
                           Qt.AlignCenter, rotulo)
        p.end()

    def mouseMoveEvent(self, evento):
        n = len(self._barras)
        i = int(evento.position().x() // (self.width() / n)) if n else -1
        if not 0 <= i < n:
            return
        rotulo, valor, comparativo = self._barras[i]
        texto = f"{rotulo}: {formatar_moeda(valor)}"
        if comparativo is not None:
            texto += f"\nMédia: {formatar_moeda(comparativo)}"
        QToolTip.showText(evento.globalPosition().toPoint(),
                          mascarar(texto) if privacidade.ocultos else texto, self)


_MODOS = (("hoje", "Hoje"), ("mes", "Este mês"), ("ano", "Este ano"))
_TITULO_MODO = {"hoje": "Vendas hoje", "mes": "Vendas do mês", "ano": "Vendas do ano"}


class _Destaque(QFrame):
    """O unico cartao cheio da tela: vendas, com seletor de periodo e barras."""

    def __init__(self, financeiro):
        super().__init__()
        self._financeiro, self._r, self._modo = financeiro, None, "hoje"
        self.setObjectName("destaqueInicio")
        self.setStyleSheet(f"QFrame#destaqueInicio {{ background:{tokens.PRIMARIA}; border:none; "
                           f"border-radius:{tokens.RADIUS_LG}px; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)

        topo = QHBoxLayout()
        topo.setSpacing(8)
        self.lbl_titulo = _rotulo("Vendas hoje" if financeiro else "Minhas vendas hoje",
                                  tokens.TAMANHO_MD, tokens.TEXTO_SOBRE_COR, 600)
        topo.addWidget(self.lbl_titulo)
        topo.addStretch()
        if financeiro:
            grupo = QButtonGroup(self)
            for chave, nome in _MODOS:
                botao = QPushButton(nome)
                botao.setCheckable(True)
                botao.setChecked(chave == "hoje")
                botao.setCursor(Qt.PointingHandCursor)
                botao.setFixedHeight(32)
                botao.setStyleSheet(f"""
                    QPushButton {{ background:transparent; color:{tokens.TEXTO_SOBRE_COR};
                                   border:1px solid {_rgba(110)}; border-radius:{tokens.RADIUS_SM}px;
                                   padding:0 12px; font-size:{tokens.TAMANHO_SM}px; font-weight:600; }}
                    QPushButton:hover {{ background:{_rgba(40)}; }}
                    QPushButton:focus {{ border:2px solid {tokens.TEXTO_SOBRE_COR}; }}
                    QPushButton:checked {{ background:{tokens.TEXTO_SOBRE_COR}; color:{tokens.PRIMARIA}; }}
                """)
                botao.clicked.connect(lambda _=False, c=chave: self._trocar(c))
                grupo.addButton(botao)
                topo.addWidget(botao)
        layout.addLayout(topo)

        self.lbl_valor = _rotulo("—", tokens.TAMANHO_XXL, tokens.TEXTO_SOBRE_COR, 700, titulo=True)
        layout.addWidget(self.lbl_valor)
        self.lbl_nota = _rotulo("", tokens.TAMANHO_MD, tokens.TEXTO_SOBRE_COR)
        self.lbl_nota.setWordWrap(True)
        layout.addWidget(self.lbl_nota)
        self.lbl_legenda = _rotulo("", tokens.TAMANHO_SM, tokens.TEXTO_SOBRE_COR)
        self.barras = Barras()
        layout.addWidget(self.lbl_legenda)
        layout.addWidget(self.barras, stretch=1)
        self.lbl_legenda.setVisible(financeiro)
        self.barras.setVisible(financeiro)  # vendedor ve so' o numero dele

    def brilho(self):
        """Um reflexo de luz cruza o cartao uma vez (so' na 1a carga)."""
        if movimento_reduzido():
            return
        anim = QVariantAnimation(self)
        anim.setStartValue(-0.3)
        anim.setEndValue(1.3)
        anim.setDuration(900)
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._mover_brilho)
        anim.finished.connect(lambda: self._mover_brilho(None))
        self._anim_brilho = anim
        anim.start()

    def _mover_brilho(self, valor):
        self._pos_brilho = valor
        self.update()

    def paintEvent(self, evento):
        super().paintEvent(evento)
        pos = getattr(self, "_pos_brilho", None)
        if pos is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        caminho = QPainterPath()
        caminho.addRoundedRect(self.rect(), tokens.RADIUS_LG, tokens.RADIUS_LG)
        p.setClipPath(caminho)
        largura = self.width() * 0.22
        x = self.width() * pos
        grad = QLinearGradient(x, 0, x + largura, 0)
        cor = QColor(tokens.TEXTO_SOBRE_COR)
        for t, a in ((0.0, 0), (0.5, 46), (1.0, 0)):
            cor.setAlpha(a)
            grad.setColorAt(t, QColor(cor))
        p.fillRect(self.rect(), QBrush(grad))

    def mostrar(self, r):
        self._r = r
        self._pintar()

    def _trocar(self, modo):
        self._modo = modo
        if self._r:
            self._pintar()

    def _pintar(self):
        r, modo = self._r, self._modo
        d = modo_destaque(r, modo)
        if self._financeiro:
            self.lbl_titulo.setText(_TITULO_MODO[modo])
        contar(self.lbl_valor, formatar_moeda(d["total"]))
        privacidade.definir_texto(self.lbl_nota, d["nota"])
        if modo == "hoje":
            # bloquinho de cor feito com fundo (o simbolo quadrado nao existe na Figtree)
            bloco = "<span style='background-color:{}'>&nbsp;&nbsp;&nbsp;</span>".format
            fraco = QColor(tokens.PRIMARIA)
            claro = QColor(tokens.TEXTO_SOBRE_COR)
            mistura = QColor(  # branco a 43% sobre o azul
                *(round(c * 0.43 + f * 0.57) for c, f in
                               zip((claro.red(), claro.green(), claro.blue()),
                                   (fraco.red(), fraco.green(), fraco.blue()))))
            self.lbl_legenda.setText(
                f"{bloco(tokens.TEXTO_SOBRE_COR)} Hoje &nbsp;&nbsp;&nbsp; {bloco(mistura.name())} "
                f"Média das últimas {SEMANAS_MEDIA} {r['dia_semana']}s"
            )
        else:
            self.lbl_legenda.setText("Por dia · hoje em destaque" if modo == "mes"
                                     else "Por mês · mês atual em destaque")
        self.barras.definir(d["barras"], d["destaque"])


class _BarraFina(QWidget):
    """Barrinha de ranking: o lider em azul, o resto em cinza-azulado."""

    def __init__(self, proporcao, lider):
        super().__init__()
        self.setFixedHeight(8)
        self._proporcao = proporcao
        self._cor = tokens.PRIMARIA if lider else tokens.GRAFICO_NEUTRO

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tokens.BORDA))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 8), 4, 4)
        p.setBrush(QColor(self._cor))
        p.drawRoundedRect(QRectF(0, 0, self.width() * self._proporcao, 8), 4, 4)
        p.end()


class Inicio(QWidget):

    tarefa_escolhida = Signal(str)  # "fiado" | "estoque" | "boletos"

    def __init__(self, usuario_id=None):
        super().__init__()
        self._carregando = False
        self._financeiro = usuario_tem_permissao("financeiro.ver")
        self.setStyleSheet(f"background:{tokens.FUNDO};")

        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.NoFrame)
        rolagem.setStyleSheet("QScrollArea { background:transparent; border:none; }")
        externo.addWidget(rolagem)

        conteudo = QWidget()
        conteudo.setStyleSheet("background:transparent;")
        rolagem.setWidget(conteudo)
        miolo = QHBoxLayout(conteudo)
        miolo.setContentsMargins(24, 24, 24, 40)
        coluna = QWidget()
        coluna.setMaximumWidth(1320)
        miolo.addWidget(coluna)
        layout = QVBoxLayout(coluna)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        # ---- titulo (o dia) + selo do caixa
        topo = QHBoxLayout()
        self.lbl_titulo = _rotulo("", tokens.TAMANHO_XXL, tokens.TEXTO, 700, titulo=True)
        topo.addWidget(self.lbl_titulo, stretch=1)
        self.selo_caixa = QLabel()
        topo.addWidget(self.selo_caixa, alignment=Qt.AlignBottom)
        layout.addLayout(topo)

        # ---- para fazer hoje
        self.para_fazer = ParaFazerHoje()
        self.para_fazer.acao.connect(self.tarefa_escolhida)
        layout.addWidget(self.para_fazer)

        # ---- destaque (vendas) + numeros do dia
        linha = QHBoxLayout()
        linha.setSpacing(16)
        self.destaque = _Destaque(self._financeiro)
        linha.addWidget(self.destaque, stretch=3)
        coluna_numeros = QVBoxLayout()
        coluna_numeros.setSpacing(16)
        self.num_caixa = _Numero("No caixa agora")
        self.num_ticket = _Numero("Ticket médio")
        self.num_fiado = _Numero("Recebido de fiado")
        # vendedor nao ve dinheiro da loja (mesma regra do antigo painel)
        for numero in ([self.num_caixa, self.num_ticket, self.num_fiado] if self._financeiro else [self.num_fiado]):
            coluna_numeros.addWidget(numero, stretch=1)
        linha.addLayout(coluna_numeros, stretch=1)
        layout.addLayout(linha)

        # ---- mais vendidos
        cartao_top = _cartao("cartaoTop")
        self.lista_top = QVBoxLayout(cartao_top)
        self.lista_top.setContentsMargins(24, 16, 24, 16)
        self.lista_top.setSpacing(0)
        layout.addWidget(cartao_top)
        layout.addStretch()

        self.carregar()

    def carregar(self):
        if self._carregando:
            return
        self._carregando = True
        rodar_em_thread(self, _buscar_dados_inicio, ao_sucesso=self._ao_carregar,
                        ao_erro=self._ao_erro, ao_finalizar=self._ao_finalizar)

    def _ao_finalizar(self):
        self._carregando = False

    def _ao_erro(self, erro):
        QMessageBox.critical(self, "Erro", f"Não foi possível carregar o Início.\n{erro}")

    def _ao_carregar(self, resultado):
        # nada mudou (e a hora é a mesma, por causa do "até as Xh"): não refaz a tela
        chave = (resultado, datetime.now().strftime("%Y%m%d%H"))
        if chave == getattr(self, "_ultima_carga", None):
            return
        self._ultima_carga = chave
        try:
            (usuario, dados, vendas, produtos, contas, clientes, movimentos, caixa) = resultado
            agora = datetime.now()
            self.lbl_titulo.setText(f"{DIAS_TITULO[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]}")
            self._pintar_selo_caixa(caixa if isinstance(caixa, dict) else None)

            self.para_fazer.definir(tarefas_do_dia(
                produtos, contas, clientes, movimentos, financeiro=self._financeiro,
            ))

            r = resumo_inicio(vendas, dados or {}, movimentos, {p["id"]: p for p in produtos})
            self.destaque.mostrar(r)
            self.num_caixa.definir(formatar_moeda(r["caixa"]), "nos caixas abertos agora")
            self.num_ticket.definir(formatar_moeda(r["ticket"]), f"Média do mês: {formatar_moeda(r['ticket_mes'])}")
            n = r["pagamentos_fiado"]
            self.num_fiado.definir(
                formatar_moeda(r["recebido_fiado"]),
                f"{n} {'pagamento' if n == 1 else 'pagamentos'} hoje",
                tokens.SUCESSO if n else None,
            )
            self._pintar_top(r["mais_vendidos"])
            if not getattr(self, "_entrou", False):
                self._entrou = True
                self._entrada_escalonada()
        except Exception as erro:
            self._ao_erro(erro)

    def _entrada_escalonada(self):
        """Na 1a carga os blocos entram um depois do outro (fade curto)."""
        blocos = [self.para_fazer, self.destaque, self.num_caixa, self.num_ticket,
                  self.num_fiado, self.findChild(QFrame, "cartaoTop")]
        if movimento_reduzido():
            return
        for i, bloco in enumerate(b for b in blocos if b is not None and b.isVisibleTo(self)):
            invisivel = QGraphicsOpacityEffect(bloco)  # esconde ja, senao pisca antes do fade
            invisivel.setOpacity(0.0)
            bloco.setGraphicsEffect(invisivel)
            QTimer.singleShot(70 * i, lambda b=bloco: fade_in(b, 220))
        QTimer.singleShot(250, self.destaque.brilho)

    def _pintar_selo_caixa(self, caixa):
        if caixa:
            quando = _quando(caixa.get("data_abertura"))
            texto = f"Caixa aberto desde {quando:%H:%M}" if quando else "Caixa aberto"
            fundo, cor = tokens.SUCESSO_CLARO, tokens.SUCESSO
        else:
            texto, fundo, cor = "Caixa fechado", tokens.ALERTA_CLARO, tokens.ALERTA_TEXTO
        self.selo_caixa.setText(texto)
        self.selo_caixa.setStyleSheet(
            f"background:{fundo}; color:{cor}; border-radius:14px; padding:6px 14px; "
            f"font-size:{tokens.TAMANHO_MD}px; font-weight:700;"
        )

    def _pintar_top(self, mais_vendidos):
        while self.lista_top.count():
            item = self.lista_top.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        titulo = _rotulo("Mais vendidos hoje", 17, tokens.TEXTO, 700)
        titulo.setContentsMargins(0, 0, 0, 8)
        self.lista_top.addWidget(titulo)
        if not mais_vendidos:
            self.lista_top.addWidget(_rotulo("Nenhuma venda hoje ainda.", tokens.TAMANHO_MD,
                                             tokens.TEXTO_TERCIARIO))
        maior = max((qtd for _, qtd in mais_vendidos), default=1) or 1
        for pos, (nome, qtd) in enumerate(mais_vendidos, start=1):
            linha = QFrame()
            linha.setObjectName("linhaTop")
            linha.setStyleSheet(f"QFrame#linhaTop {{ border:none; border-top:1px solid {tokens.BORDA}; }}")
            hl = QHBoxLayout(linha)
            hl.setContentsMargins(0, 8, 0, 8)
            hl.setSpacing(8)
            hl.addWidget(_rotulo(str(pos), tokens.TAMANHO_MD, tokens.TEXTO_TERCIARIO, 700))
            lbl_nome = _rotulo(nome, tokens.TAMANHO_MD, tokens.TEXTO, 600)
            hl.addWidget(lbl_nome, stretch=2)
            hl.addWidget(_BarraFina(qtd / maior, lider=pos == 1), stretch=3)
            lbl_qtd = _rotulo(f"{qtd:g} un", tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO)
            lbl_qtd.setMinimumWidth(56)
            lbl_qtd.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            hl.addWidget(lbl_qtd)
            self.lista_top.addWidget(linha)
        self.lista_top.addStretch()
