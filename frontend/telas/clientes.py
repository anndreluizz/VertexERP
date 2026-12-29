import csv
from datetime import date

from PySide6.QtWidgets import QMessageBox

from telas.cadastro_cliente import CadastroClienteDialog
from telas.ficha_cliente import FichaClienteDialog
from telas.selecionar_cliente import _sem_acento, _so_digitos

# ponytail: teto fixo de linhas montadas; paginar/rolagem lazy se alguem
# precisar rolar a lista toda sem buscar
MAX_LINHAS = 60

from widgets.dialogs.message_dialog import perguntar
from services.caixa_service import entradas_caixa
from services.cliente_service import listar_clientes, reativar_cliente
from services.preferencias_service import carregar_loja_id
from services.loja_service import listar_lojas
from services.movimento_fiado_service import listar_movimentos
from services import api, cliente_analise

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QShortcut, QKeySequence, QPainter, QColor

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QSizePolicy,
    QLabel,
    QPushButton,
    QFrame,
    QScrollArea,
    QDialog,
    QComboBox,
    QFileDialog,
)

from design.seletor import Seletor
from design import tokens
from design.icons import icone, icone_pixmap
from design.lista import FaixaAtencao, PainelFixo, pagina_rolavel
from design.fonts import familia_titulo
from design.widgets import Avatar, Badge, BotaoPrimario, BotaoSecundario, BotaoSucesso, CampoTexto, Card, CardKPI
from services.worker import rodar_em_thread, em_paralelo
from utils.formatacao import formatar_moeda
from utils.periodo import rotulo_mes
from widgets.estado_async import PainelErro, cartoes_esqueleto
from widgets.toast import informar
from widgets.estado_vazio import EstadoVazio
from utils.erros import mensagem_de_erro


# rótulo exibido -> chave interna do filtro
FILTROS = [
    ("Todos", "TODOS"),
    ("Clientes ativos", "ATIVOS"),
    ("Sem movimento", "SEM_MOVIMENTO"),
    ("Inadimplentes", "INADIMPLENTES"),
    ("Em dia", "EM_DIA"),
    ("Bons pagadores", "BONS_PAGADORES"),
    ("Novos clientes", "NOVOS"),
    # aba so' deles: divida baixada como perda, fora de todo o resto
    ("Negativados", "NEGATIVADOS"),
]

# icone (lucide) de cada filtro -- nao ha "clock" no pacote baixado,
# "calendar" fica o mais proximo pra "Sem Movimento"
_ICONES_FILTRO = {
    "TODOS": "users",
    "ATIVOS": "user",
    "SEM_MOVIMENTO": "calendar",
    "INADIMPLENTES": "alert-triangle",
    "EM_DIA": "check",
    "BONS_PAGADORES": "star",
    "NOVOS": "user",
    "NEGATIVADOS": "lock",
}

# rótulo exibido -> chave interna da ordenação, na ordem que aparece no combo
ORDENACOES = [
    ("Último Movimento (mais recente primeiro)", "MOVIMENTO_RECENTE"),
    ("Último Movimento (mais antigo primeiro)", "MOVIMENTO_ANTIGO"),
    ("Última compra", "ULTIMA_COMPRA"),
    ("Maior compra", "MAIOR_COMPRA"),
    ("Maior saldo devedor", "MAIOR_SALDO"),
    ("Nome (A-Z)", "NOME_AZ"),
    ("Nome (Z-A)", "NOME_ZA"),
    ("Cliente mais antigo", "CADASTRO_ANTIGO"),
    ("Cliente mais novo", "CADASTRO_NOVO"),
]

def _buscar_dados_clientes(loja_id):
    """Roda na worker thread (ver services/worker.py) -- as 3 chamadas
    de rede + a agregacao de carregar() (nenhuma toca widget, so' monta
    dict/soma numero, seguro rodar fora da GUI thread).

    As 3 chamadas nao dependem uma da outra (cada uma busca uma lista
    inteira separada), entao disparam em paralelo em vez de em fila --
    numa conexao com latencia alta (ex.: terminal remoto via VPN), 3
    chamadas sequenciais somam 3x a latencia por chamada; em paralelo
    o tempo total fica perto do da mais lenta das 3."""

    # recebido de fiado e' dinheiro da loja: sai do caixa onde entrou
    # (Caixa.loja_id). Sem loja no combo, usa a loja deste terminal --
    # senao a Filial via os recebimentos da Matriz somados aos dela.
    loja_recebido = loja_id if loja_id is not None else carregar_loja_id()

    # vendedor nao ve o card (nem pode: /caixa/entradas e' 403 pra ele,
    # e o 403 derrubava a tela inteira de Clientes)
    chamadas = [(listar_clientes, loja_id), (listar_movimentos,)]
    if api.usuario_tem_permissao("financeiro.ver"):
        # so' o mes corrente (dia 1 ate' hoje): o total desde sempre nao dizia nada
        hoje = date.today()
        chamadas.append((entradas_caixa, hoje.replace(day=1), hoje, loja_recebido))
    clientes, movimentos_fiado, *resto = em_paralelo(*chamadas)
    entradas = resto[0] if resto else {}

    movimentos_por_cliente = {}
    for mov in movimentos_fiado:
        cid = mov.get("cliente_id")
        if cid is None:
            continue
        movimentos_por_cliente.setdefault(cid, []).append(mov)

    agregados_por_cliente = {}
    for cliente in clientes:
        agr = cliente_analise.calcular_agregados(
            cliente, movimentos_por_cliente.get(cliente["id"], [])
        )
        agregados_por_cliente[cliente["id"]] = agr
        cliente["saldo_fiado"] = agr["saldo_devedor"]

    recebido_fiado_total = float(entradas.get("fiado_recebido", 0) or 0)

    return (
        clientes,
        agregados_por_cliente,
        recebido_fiado_total,
        movimentos_por_cliente,
    )


def _status_cliente(cliente, agr, prazo_dias):
    """(texto, variante do Badge) do selo de cada linha -- prioridade:
    inativo > inadimplente > perto do limite > devendo > em dia. É o
    que faz quem precisa de atenção saltar aos olhos na lista sem abrir
    a ficha."""

    if cliente.get("negativado"):
        return "Negativado", "erro"

    if not cliente.get("ativo", True):
        return "Inativo", "neutro"

    if not agr:
        return "Sem movimento", "neutro"

    # sem selo "Atrasado · N dias" (pedido do dono, 12/12): quem esta' atrasado
    # aparece como "Fiado em aberto" aqui; o filtro Inadimplentes e o cartao
    # do topo continuam existindo
    if cliente_analise.eh_inadimplente(agr, prazo_dias):
        return "Inadimplente", "erro"

    if cliente_analise.eh_em_dia(agr):
        return "Em dia", "sucesso"

    limite = float(cliente.get("limite_credito") or 0)
    if limite > 0 and agr["saldo_devedor"] / limite >= 0.85:
        return "Perto do limite", "alerta"

    return "Fiado em aberto", "info"


def _cor_variante(variante):
    return {
        "erro": tokens.ERRO,
        "alerta": tokens.ALERTA,
        "sucesso": tokens.SECUNDARIA,
        "info": tokens.PRIMARIA,
    }.get(variante, tokens.TEXTO_TERCIARIO)


def _rotulo(texto, tamanho=None, cor=None, peso=400):
    lbl = QLabel(texto)
    lbl.setStyleSheet(f"""
        background:transparent; border:none;
        font-size:{tamanho or tokens.TAMANHO_SM}px;
        font-weight:{peso}; color:{cor or tokens.TEXTO};
    """)
    return lbl


def _limpar_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            # esconde já -- o deleteLater só roda na próxima volta do
            # event loop e o widget velho apareceria por cima do novo
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _limpar_layout(item.layout())


def _perfil(agr, prazo_dias):
    """'Cliente Frequente' etc. de calcular_pontuacao, sem o emoji do
    começo (pode não renderizar em toda máquina) e sem o 'Cliente'."""
    if not agr:
        return "—"
    texto = cliente_analise.calcular_pontuacao(agr, prazo_dias)
    return texto.partition(" ")[2].replace("Cliente ", "") or texto


def _data_curta(valor):
    return valor.strftime("%d/%m/%Y") if valor else "—"


class _BarraLimite(QWidget):
    """Barrinha fina de quanto do limite de crédito já foi usado --
    pintada à mão (QProgressBar com stylesheet não arredonda o
    preenchimento direito em todo estilo do Qt)."""

    def __init__(self, fracao, cor, parent=None):
        super().__init__(parent)
        self._fracao = max(0.0, min(1.0, fracao))
        self._cor = QColor(cor)
        self.setFixedHeight(6)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        raio = self.height() / 2
        p.setBrush(QColor(tokens.BORDA))
        p.drawRoundedRect(self.rect(), raio, raio)
        if self._fracao > 0:
            cheio = self.rect()
            cheio.setWidth(max(int(self.width() * self._fracao), self.height()))
            p.setBrush(self._cor)
            p.drawRoundedRect(cheio, raio, raio)


class ClienteLinha(QFrame):
    """Uma linha da lista de clientes: avatar, nome/telefone, uso do
    limite, saldo e selo de status. Clique seleciona (mostra no painel
    ao lado); duplo clique ou Enter abre a ficha completa."""

    selecionado = Signal(dict)
    abrir = Signal(dict)

    def __init__(self, cliente, agr, prazo_dias):

        super().__init__()

        self.cliente = cliente
        self.setObjectName("ClienteLinha")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(cliente.get("nome") or "Cliente")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(16)

        layout.addWidget(Avatar(cliente.get("nome", ""), tamanho=36))

        col_nome = QVBoxLayout()
        col_nome.setSpacing(1)
        linha_nome = QHBoxLayout()
        linha_nome.setSpacing(8)
        linha_nome.addWidget(
            _rotulo(cliente.get("nome") or "", tokens.TAMANHO_MD, peso=600)
        )
        selo = cliente_analise.selo_pagador(agr, prazo_dias)
        if selo:
            linha_nome.addWidget(Badge(*selo))
        linha_nome.addStretch()
        col_nome.addLayout(linha_nome)
        col_nome.addWidget(_rotulo(
            cliente.get("telefone") or "Sem telefone",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        ))
        layout.addLayout(col_nome, stretch=1)

        saldo = float((agr or {}).get("saldo_devedor", 0) or 0)
        texto_status, variante = _status_cliente(cliente, agr, prazo_dias)
        if cliente.get("negativado"):
            # o valor da linha e' o dinheiro perdido (divida baixada)
            saldo = float((agr or {}).get("perdido", 0) or 0)
            texto_status = "Negativado · perdido"

        # uso do limite -- só quem tem limite definido; sem limite, um
        # espaço vazio do mesmo tamanho mantém as colunas alinhadas
        col_limite = QWidget()
        col_limite.setFixedWidth(110)
        col_limite.setStyleSheet("background:transparent;")
        lim_layout = QVBoxLayout(col_limite)
        lim_layout.setContentsMargins(0, 0, 0, 0)
        lim_layout.setSpacing(4)

        limite = float(cliente.get("limite_credito") or 0)
        if limite > 0:
            fracao = max(saldo, 0) / limite
            lim_layout.addWidget(_BarraLimite(fracao, _cor_variante(variante)))
            lim_layout.addWidget(_rotulo(
                f"{fracao:.0%} do limite", tokens.TAMANHO_XS, tokens.TEXTO_TERCIARIO
            ))
        layout.addWidget(col_limite)

        # largura fixa pra barra de limite ficar na mesma coluna em toda
        # linha, não importa o tamanho do valor/selo
        col_valor_w = QWidget()
        col_valor_w.setFixedWidth(150)
        col_valor_w.setStyleSheet("background:transparent;")
        col_valor = QVBoxLayout(col_valor_w)
        col_valor.setContentsMargins(0, 0, 0, 0)
        col_valor.setSpacing(3)
        # quem deve aparece em vermelho e grande; quem nao deve, apagado
        lbl_saldo = _rotulo(
            formatar_moeda(saldo),
            tokens.TAMANHO_LG if saldo > 0.009 else tokens.TAMANHO_MD,
            cor=tokens.ERRO if saldo > 0.009 else tokens.TEXTO_TERCIARIO,
            peso=800 if saldo > 0.009 else 600,
        )
        lbl_saldo.setAlignment(Qt.AlignRight)
        col_valor.addWidget(lbl_saldo)
        col_valor.addWidget(Badge(texto_status, variante), 0, Qt.AlignRight)
        layout.addWidget(col_valor_w)

        self._ativo = None
        self.definir_selecionado(False)

    def definir_selecionado(self, ativo):

        # roda pra todas as linhas a cada busca; setStyleSheet e' caro
        if ativo == self._ativo:
            return
        self._ativo = ativo

        fundo = tokens.PRIMARIA_CLARA if ativo else "transparent"
        borda = tokens.PRIMARIA if ativo else "transparent"
        self.setStyleSheet(f"""
            #ClienteLinha {{
                background:{fundo};
                border:none;
                border-left:3px solid {borda};
                border-bottom:1px solid {tokens.BORDA};
            }}
            #ClienteLinha:hover {{
                background:{tokens.PRIMARIA_CLARA if ativo else tokens.FUNDO};
            }}
            #ClienteLinha:focus {{ border-left:3px solid {tokens.PRIMARIA}; }}
        """)

    def mousePressEvent(self, event):
        self.selecionado.emit(self.cliente)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.abrir.emit(self.cliente)
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.abrir.emit(self.cliente)
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        # navegar com Tab já seleciona, igual a clicar
        self.selecionado.emit(self.cliente)
        super().focusInEvent(event)


class PainelCliente(Card):
    """Painel à direita da lista com o resumo do cliente selecionado --
    saldo, limite, datas e as últimas movimentações do fiado, mais
    atalhos pras ações do dia a dia (receber, cobrar, abrir a ficha)."""

    abrir_ficha = Signal(dict)
    receber = Signal(dict)
    cobrar = Signal(dict)
    reativar = Signal(dict)
    lancar = Signal(dict)
    extrato = Signal(dict)

    def __init__(self, parent=None):

        super().__init__(parent)

        self.setFixedWidth(430)

        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 16)
        externo.setSpacing(16)

        # o resumo rola sozinho e os botões ficam fixos embaixo -- sem
        # isso a altura mínima do painel (todo o conteúdo empilhado)
        # forçava a tela inteira a ficar alta e, em janela menor, o fim
        # da lista de clientes ficava cortado sem conseguir rolar até lá
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rolagem.setStyleSheet("QScrollArea { border:none; background:transparent; }")
        conteudo = QWidget()
        conteudo.setStyleSheet("background:transparent;")
        self._layout = QVBoxLayout(conteudo)
        self._layout.setContentsMargins(24, 24, 24, 4)
        self._layout.setSpacing(16)
        rolagem.setWidget(conteudo)
        externo.addWidget(rolagem, stretch=1)

        self._acoes = QVBoxLayout()
        self._acoes.setContentsMargins(24, 0, 24, 0)
        self._acoes.setSpacing(8)
        externo.addLayout(self._acoes)

        self.mostrar(None)

    def mostrar(self, cliente, agr=None, movimentos=None, prazo_dias=None):

        _limpar_layout(self._layout)
        _limpar_layout(self._acoes)

        if cliente is None:
            vazio = _rotulo(
                "Escolha um cliente na lista pra ver o resumo aqui.",
                tokens.TAMANHO_BASE, tokens.TEXTO_TERCIARIO,
            )
            vazio.setWordWrap(True)
            vazio.setAlignment(Qt.AlignCenter)
            self._layout.addStretch()
            self._layout.addWidget(vazio)
            self._layout.addStretch()
            return

        agr = agr or {}
        prazo_dias = prazo_dias or cliente_analise.PRAZO_INADIMPLENCIA_PADRAO

        # ---- cabeçalho (Vertex 2.0 = prototipo)
        saldo = float(agr.get("saldo_devedor", 0) or 0)
        texto_status, variante = _status_cliente(cliente, agr, prazo_dias)

        topo = QHBoxLayout()
        topo.setSpacing(16)
        topo.addWidget(Avatar(cliente.get("nome", ""), tamanho=56))
        col = QVBoxLayout()
        col.setSpacing(2)
        nome = _rotulo(cliente.get("nome") or "", 20, peso=700)
        nome.setWordWrap(True)
        col.addWidget(nome)
        desde = cliente_analise._parse_data(cliente.get("criado_em"))
        contato = " · ".join(p for p in (
            cliente.get("telefone"), f"cliente desde {desde.year}" if desde else None,
        ) if p)
        col.addWidget(_rotulo(contato or f"Cód. {cliente.get('id')}",
                              tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO))
        col.addWidget(Badge(texto_status, variante), 0, Qt.AlignLeft)
        topo.addLayout(col, stretch=1)
        self._layout.addLayout(topo)

        # ---- 3 quadros: deve / limite / paga em media
        quadros = QGridLayout()
        quadros.setSpacing(8)
        limite = float(cliente.get("limite_credito") or 0)
        dias_pag = agr.get("dias_desde_ultimo_pagamento")
        for posicao, (rotulo, valor, cor) in enumerate((
            ("Deve", formatar_moeda(saldo), tokens.ERRO if variante == "erro" else tokens.TEXTO),
            ("Limite", formatar_moeda(limite) if limite > 0 else "—", tokens.TEXTO),
            ("Último pagamento", ("Pagou hoje" if dias_pag == 0 else "Pagou há 1 dia" if dias_pag == 1 else f"Pagou há {dias_pag} dias") if dias_pag is not None else "Nunca pagou", tokens.TEXTO),
        )):
            q = QFrame()
            q.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            q.setStyleSheet(f"QFrame {{ background:{tokens.FUNDO}; border-radius:{tokens.RADIUS_MD}px; }}")
            ql = QVBoxLayout(q)
            ql.setContentsMargins(16, 8, 16, 8)
            ql.setSpacing(2)
            ql.addWidget(_rotulo(rotulo, tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO))
            lbl = _rotulo(valor, 17, cor, 700)
            lbl.setStyleSheet(lbl.styleSheet() + f" font-family:'{familia_titulo()}';")
            ql.addWidget(lbl)
            # Deve e Limite lado a lado; Último pagamento embaixo, na largura toda
            # (3 em fila cortavam "R$ 12.345,6" e "Pagou há 1")
            if posicao < 2:
                quadros.addWidget(q, 0, posicao)
            else:
                quadros.addWidget(q, 1, 0, 1, 2)
        self._layout.addLayout(quadros)

        # ---- acoes em grade 2x2
        grade = QGridLayout()
        grade.setSpacing(8)
        botoes = []
        if not cliente.get("ativo", True):
            bt = BotaoPrimario("Reativar cliente", icone_nome="check")
            bt.clicked.connect(lambda: self.reativar.emit(cliente))
            botoes.append(bt)
        else:
            if saldo > 0.009 and api.usuario_pode("fiado.receber"):
                bt = BotaoSucesso("Receber", icone_nome="wallet")
                bt.clicked.connect(lambda: self.receber.emit(cliente))
                botoes.append(bt)
            if not cliente.get("negativado") and api.usuario_pode("vendas.criar"):
                bt = BotaoSecundario("Lançar fiado", icone_nome="plus")
                bt.clicked.connect(lambda: self.lancar.emit(cliente))
                botoes.append(bt)
            if cliente.get("telefone") and saldo > 0.009:
                bt = BotaoSecundario("Cobrar no WhatsApp", icone_nome="message-circle")
                bt.setToolTip("Enviar mensagem de cobrança pelo WhatsApp")
                bt.clicked.connect(lambda: self.cobrar.emit(cliente))
                botoes.append(bt)
            if cliente.get("telefone"):
                bt = BotaoSecundario("Enviar extrato", icone_nome="file-text")
                bt.clicked.connect(lambda: self.extrato.emit(cliente))
                botoes.append(bt)
        for k, bt in enumerate(botoes):
            bt.setMinimumHeight(46)
            # encolhe pra caber no painel (texto+icone pediam mais largura)
            bt.setMinimumWidth(0)
            bt.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            grade.addWidget(bt, k // 2, k % 2)
        self._layout.addLayout(grade)

        # ---- extrato desde o ultimo pagamento
        self._layout.addWidget(_rotulo("Extrato desde o último pagamento", tokens.TAMANHO_MD, peso=700))
        for mov in extrato_desde_ultimo_pagamento(movimentos or []):
            pagamento = mov.get("tipo") != "COMPRA"
            linha_frame = QFrame()
            linha_frame.setStyleSheet(
                f"QFrame {{ border:none; border-top:1px solid {tokens.BORDA}; background:transparent; }}"
            )
            linha = QHBoxLayout(linha_frame)
            linha.setContentsMargins(0, 8, 0, 8)
            linha.setSpacing(8)
            data = cliente_analise._parse_data(mov.get("data"))
            linha.addWidget(_rotulo(data.strftime("%d/%m") if data else "—",
                                    tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO))
            descricao = mov.get("descricao") or ("Pagamento" if pagamento else "Compra no fiado")
            lbl_desc = _rotulo(descricao, tokens.TAMANHO_MD)
            lbl_desc.setWordWrap(True)
            linha.addWidget(lbl_desc, stretch=1)
            valor = float(mov.get("valor", 0) or 0)
            linha.addWidget(_rotulo(
                f"− {formatar_moeda(valor)}" if pagamento else formatar_moeda(valor),
                tokens.TAMANHO_MD, tokens.SECUNDARIA if pagamento else tokens.TEXTO, 700,
            ))
            self._layout.addWidget(linha_frame)
        if not movimentos:
            self._layout.addWidget(_rotulo("Nenhuma movimentação no fiado ainda.",
                                           tokens.TAMANHO_SM, tokens.TEXTO_TERCIARIO))

        self._layout.addStretch()

        bt_ficha = BotaoSecundario("Abrir ficha completa", icone_nome="user")
        bt_ficha.clicked.connect(lambda: self.abrir_ficha.emit(cliente))
        self._acoes.addWidget(bt_ficha)


def extrato_desde_ultimo_pagamento(movimentos, maximo=8):
    """Do ultimo pagamento (ou haver) pra frente, em ordem de data -- o
    que o cliente ainda deve 'desta rodada'. Sem pagamento: as ultimas."""
    ordenados = sorted(movimentos, key=lambda m: str(m.get("data") or ""))
    ultimo = max((k for k, m in enumerate(ordenados) if m.get("tipo") != "COMPRA"), default=None)
    trecho = ordenados[ultimo:] if ultimo is not None else ordenados
    return trecho[-maximo:]


class Clientes(QWidget):

    voltar = Signal()

    def __init__(self):
        super().__init__()

        self.clientes = []
        self._clientes_filtrados = []
        self.agregados_por_cliente = {}
        self.movimentos_por_cliente = {}
        self._selecionado_id = None
        self._linhas = {}
        self._ordem_grid = []
        self._limite_linhas = MAX_LINHAS
        self.filtro_status = "TODOS"
        self._carregando = False
        self.ordenacao = "MAIOR_SALDO"
        self.prazo_inadimplencia = cliente_analise.PRAZO_INADIMPLENCIA_PADRAO

        self.setStyleSheet(f"background:{tokens.FUNDO};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(16)

        # ======================
        # CABEÇALHO
        # ======================

        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(16)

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

        titulo = QLabel("Clientes e fiado")
        titulo.setStyleSheet(f"""
            background:transparent; font-size:28px; font-family:'{familia_titulo()}';
            font-weight:700; color:{tokens.TEXTO};
        """)

        subtitulo = QLabel(
            "Gerencie seus clientes, acompanhe o fiado e mantenha um "
            "bom relacionamento."
        )
        subtitulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_MD}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)

        col_titulo.addWidget(titulo)
        col_titulo.addWidget(subtitulo)

        self.bt_exportar = BotaoSecundario("Exportar CSV", icone_nome="download")
        self.bt_exportar.clicked.connect(self.exportar_csv)

        self.bt_novo = BotaoPrimario("Novo cliente", icone_nome="plus")
        self.bt_novo.clicked.connect(self.novo_cliente)
        self.bt_novo.setVisible(api.usuario_pode("clientes.cadastrar"))

        cabecalho.addWidget(self.bt_voltar)
        cabecalho.addLayout(col_titulo)
        cabecalho.addStretch()
        cabecalho.addWidget(self.bt_exportar)
        cabecalho.addWidget(self.bt_novo)

        layout.addLayout(cabecalho)

        # tudo abaixo do cabeçalho rola junto: os cards somem ao descer a
        # lista em vez de ficarem fixos ocupando a tela
        rolagem_pagina, layout = pagina_rolavel(layout)
        rolagem_pagina.verticalScrollBar().valueChanged.connect(self._ao_rolar)

        self.faixa_atencao = FaixaAtencao()
        layout.addWidget(self.faixa_atencao)

        # ======================
        # CARDS DE RESUMO
        # ======================

        resumo_layout = QGridLayout()
        resumo_layout.setSpacing(16)

        # 4 números que respondem "quanto tenho na rua e quem preciso
        # cobrar" -- as contagens de Ativos/Sem Movimento/Novos que antes
        # tinham card próprio agora aparecem no próprio botão de filtro
        self.card_a_receber = CardKPI(
            "Fiado em aberto", "credit-card", tokens.PRIMARIA, destaque=True
        )
        self.card_recebido_fiado = CardKPI("Fiado recebido no mês", "wallet", tokens.SECUNDARIA)
        self.card_devendo = CardKPI("Clientes devendo", "users", tokens.PRIMARIA)
        self.card_inadimplentes = CardKPI("Inadimplentes", "alert-triangle", tokens.ERRO)

        for coluna, card in enumerate((
            self.card_a_receber,
            self.card_recebido_fiado,
            self.card_devendo,
            self.card_inadimplentes,
        )):
            resumo_layout.addWidget(card, 0, coluna)
            resumo_layout.setColumnStretch(coluna, 1)

        # Vendedor ve o saldo de cada cliente, nao o total da loja
        if api.usuario_tem_permissao("financeiro.ver"):
            layout.addLayout(resumo_layout)
        else:
            for coluna in range(resumo_layout.count()):
                resumo_layout.itemAt(coluna).widget().hide()

        # ======================
        # BUSCA + FILTRO
        # ======================

        # linha 1: busca + prazo/ordenação/loja; linha 2: filtros de
        # status + contagem. (Antes os 6 filtros dividiam a linha com a
        # busca e espremiam o campo até cortar o texto de exemplo.)
        barra = QHBoxLayout()
        barra.setSpacing(8)

        self.pesquisa = CampoTexto("Buscar por nome, telefone ou CPF/CNPJ...")
        self.pesquisa.setMinimumWidth(260)
        self.pesquisa.textChanged.connect(self.filtrar_clientes)

        barra.addWidget(self.pesquisa, stretch=1)

        def _legenda(texto):
            lbl = QLabel(texto)
            lbl.setStyleSheet(f"""
                background:transparent; color:{tokens.TEXTO_TERCIARIO};
                font-size:{tokens.TAMANHO_SM}px; font-weight:700;
            """)
            return lbl

        estilo_combo = f"""
            QComboBox {{
                border:1px solid {tokens.BORDA}; border-radius:{tokens.RADIUS_SM}px;
                padding:0 12px; background:{tokens.CARD}; color:{tokens.TEXTO};
            }}
        """

        self.combo_prazo = Seletor()
        for dias in cliente_analise.PRAZOS_INADIMPLENCIA:
            self.combo_prazo.addItem(f"Atraso: {dias} dias", dias)
        self.combo_prazo.setCurrentIndex(
            cliente_analise.PRAZOS_INADIMPLENCIA.index(
                cliente_analise.PRAZO_INADIMPLENCIA_PADRAO
            )
        )
        self.combo_prazo.setToolTip("Prazo de inadimplência")
        self.combo_prazo.setMinimumHeight(40)
        self.combo_prazo.setCursor(Qt.PointingHandCursor)
        self.combo_prazo.setStyleSheet(estilo_combo)
        self.combo_prazo.currentIndexChanged.connect(self.alterar_prazo_inadimplencia)

        self.combo_ordenacao = Seletor()
        for rotulo, chave in ORDENACOES:
            self.combo_ordenacao.addItem(rotulo, chave)
        self.combo_ordenacao.setToolTip("Ordenar por")
        # padrao: quem mais deve primeiro (o que importa pra cobrar)
        self.combo_ordenacao.setCurrentIndex(
            [c for _, c in ORDENACOES].index("MAIOR_SALDO")
        )
        self.combo_ordenacao.setMinimumHeight(40)
        self.combo_ordenacao.setMinimumWidth(250)
        self.combo_ordenacao.setCursor(Qt.PointingHandCursor)
        self.combo_ordenacao.setStyleSheet(estilo_combo)
        self.combo_ordenacao.currentIndexChanged.connect(self.alterar_ordenacao)

        self.combo_loja_filtro = Seletor()
        self.combo_loja_filtro.setMinimumHeight(40)
        self.combo_loja_filtro.setCursor(Qt.PointingHandCursor)
        self.combo_loja_filtro.setStyleSheet(estilo_combo)
        self._carregar_combo_lojas()
        self.combo_loja_filtro.currentIndexChanged.connect(self.carregar)

        barra.addWidget(self.combo_prazo)
        barra.addWidget(_legenda("Ordenar:"))
        barra.addWidget(self.combo_ordenacao)
        barra.addWidget(self.combo_loja_filtro)

        layout.addLayout(barra)

        barra_ordenacao = QHBoxLayout()
        barra_ordenacao.setSpacing(8)

        self.botoes_status = {}

        for rotulo, chave in FILTROS:

            bt = QPushButton(rotulo)
            bt.setProperty("rotulo", rotulo)
            bt.setCheckable(True)
            bt.setCursor(Qt.PointingHandCursor)
            bt.setMinimumHeight(36)
            bt.setIcon(icone(_ICONES_FILTRO.get(chave, "users"), cor=tokens.TEXTO_SECUNDARIO, tamanho=15))
            bt.clicked.connect(
                lambda checked, c=chave: self.selecionar_status(c)
            )

            self.botoes_status[chave] = bt
            barra_ordenacao.addWidget(bt)

        barra_ordenacao.addStretch()

        self.lbl_contagem = QLabel("")
        self.lbl_contagem.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO_TERCIARIO};
            font-size:{tokens.TAMANHO_SM}px;
        """)
        barra_ordenacao.addWidget(self.lbl_contagem)

        # 8 filtros com contagem de 3 digitos passam de 1600px e a linha
        # nao quebra: sem rolagem ela empurrava a janela pra fora da tela
        faixa_filtros = QWidget()
        faixa_filtros.setStyleSheet("background:transparent;")
        barra_ordenacao.setContentsMargins(0, 0, 0, 0)
        faixa_filtros.setLayout(barra_ordenacao)
        rolagem_filtros = QScrollArea()
        rolagem_filtros.setWidget(faixa_filtros)
        rolagem_filtros.setWidgetResizable(True)
        rolagem_filtros.setFrameShape(QFrame.NoFrame)
        rolagem_filtros.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rolagem_filtros.setStyleSheet("QScrollArea { border:none; background:transparent; }")
        rolagem_filtros.setFixedHeight(
            faixa_filtros.sizeHint().height()
            + rolagem_filtros.horizontalScrollBar().sizeHint().height()
        )
        layout.addWidget(rolagem_filtros)

        # ======================
        # GRID DE CLIENTES
        # ======================

        # lista (esquerda) + resumo do cliente selecionado (direita)
        self.area_lista = QWidget()
        self.area_lista.setStyleSheet("background:transparent;")
        corpo = QHBoxLayout(self.area_lista)
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.setSpacing(16)

        self.card_lista = Card(sombra=False)
        lista_layout = QVBoxLayout(self.card_lista)
        lista_layout.setContentsMargins(0, 8, 0, 8)

        self.grid_widget = QWidget()
        self.grid_widget.setStyleSheet("background:transparent;")
        # grid de 1 coluna (e não QVBoxLayout) só pra continuar
        # compatível com cartoes_esqueleto() no carregamento
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(0)
        self.grid_layout.setAlignment(Qt.AlignTop)

        lista_layout.addWidget(self.grid_widget)

        self.painel = PainelCliente()
        self.painel.abrir_ficha.connect(self.ver_ficha)
        self.painel.receber.connect(self.receber_pagamento)
        self.painel.cobrar.connect(self.cobrar_whatsapp)
        self.painel.reativar.connect(self.reativar_cliente)
        self.painel.lancar.connect(
            lambda cliente: self._abrir_ficha(cliente, acao="lancar_fiado")
        )
        self.painel.extrato.connect(
            lambda cliente: self._abrir_ficha(cliente, acao="enviar_extrato_whatsapp")
        )

        corpo.addWidget(self.card_lista, stretch=1)
        corpo.addWidget(PainelFixo(self.painel, rolagem_pagina, altura_da_janela=True))

        layout.addWidget(self.area_lista, stretch=1)

        self.lbl_vazio = EstadoVazio(
            "Nenhum cliente cadastrado ainda.\n"
            "Cadastre o primeiro pra começar o caderninho.",
            "Cadastrar primeiro cliente",
            lambda: self.bt_novo.click(),
        )
        self.lbl_vazio.setVisible(False)

        layout.addWidget(self.lbl_vazio)

        self.painel_erro = PainelErro()
        self.painel_erro.tentar_novamente.connect(self.carregar)
        layout.addWidget(self.painel_erro)

        # ==========================================
        # ATALHOS DE TECLADO
        # ==========================================

        QShortcut(QKeySequence("F5"), self, self.carregar)
        QShortcut(QKeySequence("Ctrl+N"), self, self.novo_cliente)

        self.selecionar_status("TODOS")

        self.carregar()

    # ==========================================
    # CARREGAR CLIENTES
    # ==========================================

    def _carregar_combo_lojas(self):

        self.combo_loja_filtro.blockSignals(True)
        self.combo_loja_filtro.clear()
        self.combo_loja_filtro.addItem("Todas as lojas", None)
        self.combo_loja_filtro.blockSignals(False)

        rodar_em_thread(
            self,
            listar_lojas,
            ao_sucesso=self._ao_carregar_combo_lojas_sucesso,
        )

    def _ao_carregar_combo_lojas_sucesso(self, lojas):

        self.combo_loja_filtro.blockSignals(True)

        for loja in lojas:
            self.combo_loja_filtro.addItem(loja["nome"], loja["id"])

        self.combo_loja_filtro.blockSignals(False)

    def carregar(self):

        # trava contra carga dupla sobreposta (ver mesmo comentario em
        # telas/produtos.py::carregar) -- aqui tambem dispara pelo
        # combo de loja mudando enquanto uma carga anterior ainda nao
        # terminou
        if self._carregando:
            return
        self._carregando = True

        self.painel_erro.hide()
        self.lbl_vazio.setVisible(False)
        self.area_lista.setVisible(True)
        self._definir_controles_carregando(True)

        # já tem lista na tela: deixa ela lá e atualiza por trás (sem
        # esqueleto), assim voltar pra Clientes é instantâneo
        if not self.clientes:
            self._descartar_linhas()
            cartoes_esqueleto(self.grid_layout, n=7, colunas=1, altura=58)
            self.lbl_contagem.setText("Carregando...")

        loja_id = self.combo_loja_filtro.currentData()

        rodar_em_thread(
            self,
            _buscar_dados_clientes,
            loja_id,
            ao_sucesso=self._ao_carregar_sucesso,
            ao_erro=self._ao_carregar_erro,
            ao_finalizar=self._ao_carregar_finalizado,
        )

    def _definir_controles_carregando(self, carregando: bool):
        # bt_novo fica de fora de proposito, mesmo motivo do Produtos:
        # cadastrar cliente novo nao depende da listagem ja ter
        # terminado de carregar
        for widget in (self.bt_exportar, self.combo_ordenacao, self.combo_loja_filtro):
            widget.setEnabled(not carregando)
        for botao in self.botoes_status.values():
            botao.setEnabled(not carregando)

    def _ao_carregar_sucesso(self, dados):
        # a rede respondeu certinho, mas atualizar_cards_resumo/
        # filtrar_clientes ainda podem estourar por um dado inesperado
        # -- sem isso, uma excecao aqui deixava o skeleton preso na
        # tela pra sempre (o "finalizado" ja tinha rodado e reabilitado
        # os controles, mas nada trocava o skeleton por conteudo real
        # nem avisava o usuario que algo deu errado)
        try:
            antigos = {
                c["id"]: (c, self.agregados_por_cliente.get(c["id"]))
                for c in self.clientes
            }
            (
                self.clientes,
                self.agregados_por_cliente,
                self.recebido_fiado_total,
                self.movimentos_por_cliente,
            ) = dados

            # montar as linhas é o que pesa: só refaz as de quem mudou
            novos = {
                c["id"]: (c, self.agregados_por_cliente.get(c["id"]))
                for c in self.clientes
            }
            mudaram = [cid for cid in self._linhas if novos.get(cid) != antigos.get(cid)]
            for cid in mudaram:
                self._linhas.pop(cid).deleteLater()
            if mudaram:
                self._ordem_grid = []

            self.atualizar_cards_resumo()
            self.filtrar_clientes()
        except Exception as erro:
            self._ao_carregar_erro(erro)

    def _ao_carregar_erro(self, erro):
        self.grid_layout_limpar()
        self.area_lista.setVisible(False)
        self.lbl_vazio.setVisible(False)
        self.painel_erro.definir_mensagem(
            f"Não foi possível carregar os clientes.\n{erro}"
        )
        self.painel_erro.show()
        self.lbl_contagem.setText("")

    def _ao_carregar_finalizado(self):
        self._carregando = False
        self._definir_controles_carregando(False)

    def grid_layout_limpar(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self._descartar_linhas()

    def _descartar_linhas(self):
        for linha in self._linhas.values():
            linha.deleteLater()
        self._linhas = {}
        self._ordem_grid = []

    # ==========================================
    # CARDS DE RESUMO
    # ==========================================

    def atualizar_cards_resumo(self):

        # negativados ficam fora de tudo (contagens e a receber): a divida
        # deles e' dinheiro perdido, so' aparece na aba deles
        negativados = [c for c in self.clientes if c.get("negativado")]
        normais = [c for c in self.clientes if not c.get("negativado")]
        perdido = sum(
            float(self.agregados_por_cliente.get(c["id"], {}).get("perdido", 0) or 0)
            for c in negativados
        )

        total = len(normais)
        contagem = {chave: 0 for _, chave in FILTROS}
        contagem["TODOS"] = total
        contagem["NEGATIVADOS"] = len(negativados)

        devendo = 0
        valor_inadimplente = 0.0

        for cliente in normais:

            agr = self.agregados_por_cliente.get(cliente["id"])

            if not agr:
                continue

            if cliente_analise.eh_ativo(agr):
                contagem["ATIVOS"] += 1
            if cliente_analise.eh_sem_movimento(agr, self.prazo_inadimplencia):
                contagem["SEM_MOVIMENTO"] += 1
            if cliente_analise.eh_inadimplente(agr, self.prazo_inadimplencia):
                contagem["INADIMPLENTES"] += 1
                valor_inadimplente += agr["saldo_devedor"]
            if cliente_analise.eh_em_dia(agr):
                contagem["EM_DIA"] += 1
            else:
                devendo += 1
            if cliente_analise.eh_novo(agr):
                contagem["NOVOS"] += 1
            if cliente_analise.eh_bom_pagador(agr, self.prazo_inadimplencia):
                contagem["BONS_PAGADORES"] += 1

        total_a_receber = sum(
            float(c.get("saldo_fiado", 0) or 0) for c in normais
        )

        self.card_a_receber.definir_valor(formatar_moeda(total_a_receber))
        self.card_a_receber.definir_legenda(
            f"{devendo} cliente{'s' if devendo != 1 else ''} com saldo"
            + (f" · {formatar_moeda(perdido)} perdido (negativados)" if perdido else "")
        )
        self.card_recebido_fiado.definir_valor(
            formatar_moeda(self.recebido_fiado_total)
        )
        self.card_recebido_fiado.definir_legenda(f"pago em {rotulo_mes(date.today())} nesta loja")
        self.card_devendo.definir_valor(str(devendo))
        self.card_devendo.definir_legenda(f"de {total} cadastros")
        self.card_inadimplentes.definir_valor(str(contagem["INADIMPLENTES"]))
        self.card_inadimplentes.definir_legenda(
            f"{formatar_moeda(valor_inadimplente)} parados há mais de "
            f"{self.prazo_inadimplencia} dias"
        )

        for chave, botao in self.botoes_status.items():
            botao.setText(f"{botao.property('rotulo')}  {contagem.get(chave, 0)}")

        inadimplentes = contagem["INADIMPLENTES"]
        self.faixa_atencao.definir([(
            f"{inadimplentes} cliente{'s' if inadimplentes != 1 else ''} há mais de "
            f"{self.prazo_inadimplencia} dias sem pagar",
            "Ver lista", lambda: self.selecionar_status("INADIMPLENTES"),
        )] if inadimplentes else [])

    # ==========================================
    # FILTRO DE STATUS
    # ==========================================

    def selecionar_status(self, chave):

        self.filtro_status = chave

        for k, botao in self.botoes_status.items():

            selecionado = k == chave

            botao.setChecked(selecionado)
            botao.setIcon(icone(
                _ICONES_FILTRO.get(k, "users"),
                cor=tokens.PRIMARIA if selecionado else tokens.TEXTO_SECUNDARIO,
                tamanho=14,
            ))

            # pílula clara (e não azul cheio) -- o azul cheio fica
            # reservado pro botão de ação principal da tela
            botao.setStyleSheet(f"""
                QPushButton {{
                    background: {tokens.PRIMARIA_CLARA if selecionado else tokens.CARD};
                    color: {tokens.PRIMARIA if selecionado else tokens.TEXTO_SECUNDARIO};
                    border-radius: 18px;
                    border: 1px solid {tokens.PRIMARIA_CLARA if selecionado else tokens.BORDA};
                    font-weight: {700 if selecionado else 600};
                    font-size: {tokens.TAMANHO_SM}px;
                    padding: 0 14px;
                }}
                QPushButton:hover {{
                    background: {tokens.PRIMARIA_CLARA if selecionado else tokens.FUNDO};
                }}
            """)

        self.filtrar_clientes()

    # ==========================================
    # PRAZO DE INADIMPLÊNCIA
    # ==========================================

    def alterar_prazo_inadimplencia(self, _indice):

        self.prazo_inadimplencia = self.combo_prazo.currentData()

        # o selo de status de cada linha depende do prazo
        self._descartar_linhas()
        self.atualizar_cards_resumo()
        self.filtrar_clientes()

    # ==========================================
    # ORDENAÇÃO
    # ==========================================

    def alterar_ordenacao(self, _indice):

        self.ordenacao = self.combo_ordenacao.currentData()

        self.filtrar_clientes()

    # ==========================================
    # FILTRAR CLIENTES
    # ==========================================

    def filtrar_clientes(self):

        texto = self.pesquisa.text().lower().strip()

        negativados = self.filtro_status == "NEGATIVADOS"
        clientes = [c for c in self.clientes if bool(c.get("negativado")) == negativados]

        def agr(c):
            return self.agregados_por_cliente.get(c["id"], {})

        if self.filtro_status == "ATIVOS":
            clientes = [
                c for c in clientes if cliente_analise.eh_ativo(agr(c))
            ]
        elif self.filtro_status == "SEM_MOVIMENTO":
            clientes = [
                c for c in clientes
                if cliente_analise.eh_sem_movimento(
                    agr(c), self.prazo_inadimplencia
                )
            ]
        elif self.filtro_status == "INADIMPLENTES":
            clientes = [
                c for c in clientes
                if cliente_analise.eh_inadimplente(
                    agr(c), self.prazo_inadimplencia
                )
            ]
        elif self.filtro_status == "EM_DIA":
            clientes = [
                c for c in clientes if cliente_analise.eh_em_dia(agr(c))
            ]
        elif self.filtro_status == "NOVOS":
            clientes = [
                c for c in clientes if cliente_analise.eh_novo(agr(c))
            ]
        elif self.filtro_status == "BONS_PAGADORES":
            clientes = [
                c for c in clientes
                if cliente_analise.eh_bom_pagador(
                    agr(c), self.prazo_inadimplencia
                )
            ]

        if texto != "":

            # mesma regra do F2 do PDV: sem acento, e telefone/CPF
            # acham com ou sem pontuacao
            texto = _sem_acento(texto)
            digitos = _so_digitos(texto)

            def casa(c):
                return (
                    texto in _sem_acento(c.get("nome"))
                    or texto in _sem_acento(c.get("telefone"))
                    or texto in _sem_acento(c.get("cpf_cnpj"))
                    or (len(digitos) >= 3 and (
                        digitos in _so_digitos(c.get("telefone"))
                        or digitos in _so_digitos(c.get("cpf_cnpj"))
                    ))
                )

            clientes = [c for c in clientes if casa(c)]

        clientes = self._ordenar(clientes)

        # guardado pra exportar exatamente o que esta na tela (filtro
        # + busca + ordenacao aplicados), nao a lista inteira sem filtro
        self._clientes_filtrados = clientes

        self.lbl_contagem.setText(
            "1 cliente encontrado" if len(clientes) == 1
            else f"{len(clientes)} clientes encontrados"
        )
        if len(clientes) > self._limite_linhas:
            self.lbl_contagem.setText(
                self.lbl_contagem.text()
                + f" · mostrando {self._limite_linhas}, role para ver os outros"
            )

        # cada linha custa ~7 ms pra montar (500 clientes = ~4 s de tela
        # travada): entram de MAX_LINHAS em MAX_LINHAS conforme a pessoa
        # rola (ver _ao_rolar); a exportacao usa a lista completa acima
        self.preencher_grid(clientes[:self._limite_linhas])

    def _ao_rolar(self, posicao):
        fim = self.sender().maximum()
        if posicao >= fim - 200 and len(self._clientes_filtrados) > self._limite_linhas:
            self._limite_linhas += MAX_LINHAS
            self.filtrar_clientes()

    def _ordenar(self, clientes):

        def agr(c):
            return self.agregados_por_cliente.get(c["id"], {})

        def nome(c):
            return (c.get("nome") or "").lower()

        # datas/numeros ausentes sempre vao pro final da lista,
        # independente da direcao da ordenacao
        def chave_data(campo, reverso):
            def _chave(c):
                valor = agr(c).get(campo)
                ausente = valor is None
                if reverso:
                    return (ausente, -valor.timestamp() if valor else 0)
                return (ausente, valor.timestamp() if valor else 0)
            return _chave

        if self.ordenacao == "MOVIMENTO_RECENTE":
            return sorted(
                clientes, key=chave_data("ultima_movimentacao", True)
            )
        if self.ordenacao == "MOVIMENTO_ANTIGO":
            return sorted(
                clientes, key=chave_data("ultima_movimentacao", False)
            )
        if self.ordenacao == "ULTIMA_COMPRA":
            return sorted(clientes, key=chave_data("ultima_compra", True))
        if self.ordenacao == "MAIOR_COMPRA":
            return sorted(
                clientes,
                key=lambda c: agr(c).get("maior_compra", 0),
                reverse=True,
            )
        if self.ordenacao == "MAIOR_SALDO":
            return sorted(
                clientes,
                key=lambda c: agr(c).get("saldo_devedor", 0),
                reverse=True,
            )
        if self.ordenacao == "NOME_ZA":
            return sorted(clientes, key=nome, reverse=True)
        if self.ordenacao == "CADASTRO_ANTIGO":
            return sorted(clientes, key=chave_data("criado_em", False))
        if self.ordenacao == "CADASTRO_NOVO":
            return sorted(clientes, key=chave_data("criado_em", True))

        # NOME_AZ e qualquer chave desconhecida caem aqui
        return sorted(clientes, key=nome)

    # ==========================================
    # PREENCHER GRID
    # ==========================================

    def preencher_grid(self, clientes):

        # as linhas sao montadas uma vez por carga (montar 400 a cada
        # letra digitada levava ~2,5 s): a busca so' esconde/mostra as
        # que ja' existem e so' remonta o layout se a ordem mudar
        ids = [c["id"] for c in clientes]
        mostrar = set(ids)

        if [cid for cid in self._ordem_grid if cid in mostrar] != ids:

            while self.grid_layout.count():
                widget = self.grid_layout.takeAt(0).widget()
                # esqueleto do carregamento (as linhas ficam guardadas)
                if widget is not None and not isinstance(widget, ClienteLinha):
                    widget.deleteLater()

            for indice, cliente in enumerate(clientes):

                linha = self._linhas.get(cliente["id"])
                if linha is None:
                    linha = ClienteLinha(
                        cliente,
                        self.agregados_por_cliente.get(cliente["id"]),
                        self.prazo_inadimplencia,
                    )
                    linha.selecionado.connect(self.selecionar_cliente)
                    linha.abrir.connect(self.ver_ficha)
                    self._linhas[cliente["id"]] = linha

                self.grid_layout.addWidget(linha, indice, 0)

            self._ordem_grid = ids

        for cid, linha in self._linhas.items():
            linha.setVisible(cid in mostrar)

        self.area_lista.setVisible(len(clientes) > 0)
        self.lbl_vazio.setVisible(len(clientes) == 0)

        # mantém o mesmo cliente selecionado entre recargas/filtros; se
        # ele saiu da lista, cai pro primeiro da lista atual
        ids = [c["id"] for c in clientes]
        if self._selecionado_id not in ids:
            self._selecionado_id = ids[0] if ids else None
        self._atualizar_selecao()

    def selecionar_cliente(self, cliente):

        if cliente["id"] == self._selecionado_id:
            return
        self._selecionado_id = cliente["id"]
        self._atualizar_selecao()

    def _atualizar_selecao(self):

        for cid, linha in self._linhas.items():
            linha.definir_selecionado(cid == self._selecionado_id)

        cliente = next(
            (c for c in self.clientes if c["id"] == self._selecionado_id), None
        )
        self.painel.mostrar(
            cliente,
            self.agregados_por_cliente.get(self._selecionado_id),
            self.movimentos_por_cliente.get(self._selecionado_id, []),
            self.prazo_inadimplencia,
        )

    # ==========================================
    # AÇÕES
    # ==========================================

    def novo_cliente(self):

        from telas.cadastros_etapas import novo_cliente_assistente

        tela = novo_cliente_assistente(self)

        if tela.exec() != QDialog.Accepted:
            return

        self.carregar()

    def ver_ficha(self, cliente):

        self._abrir_ficha(cliente)

    def receber_pagamento(self, cliente):
        # reaproveita o fluxo de pagamento da ficha (checagem de saldo,
        # diálogo, recibo) em vez de duplicar aqui -- a ficha abre e já
        # chama o "Registrar pagamento" assim que aparece na tela
        self._abrir_ficha(cliente, acao="registrar_pagamento")

    def cobrar_whatsapp(self, cliente):
        self._abrir_ficha(cliente, acao="enviar_cobranca_whatsapp")

    def _abrir_ficha(self, cliente, acao=None):

        tela = FichaClienteDialog(cliente, parent=self)

        if acao:
            QTimer.singleShot(0, getattr(tela, acao))

        tela.exec()

        self.carregar()

    def reativar_cliente(self, cliente):

        resposta = perguntar(
            self,
            "Reativar cliente",
            f"Reativar \"{cliente.get('nome')}\"?", sim="Reativar cliente", nao="Cancelar")

        if resposta != QMessageBox.Yes:
            return

        response = reativar_cliente(cliente["id"])

        if response.status_code != 200:
            try:
                erro = response.json()["detail"]
            except Exception:
                erro = response.text
            QMessageBox.critical(self, "Erro", mensagem_de_erro(erro))
            return

        self.carregar()

    def exportar_csv(self):

        # exporta exatamente o que esta na tela agora (filtro + busca +
        # ordenacao aplicados), nao a base de clientes inteira
        if not self._clientes_filtrados:
            informar(
                self,
                "Nada para exportar",
                "Não há clientes na lista atual pra exportar.",
            )
            return

        caminho, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar Clientes (CSV)",
            "clientes.csv",
            "Arquivo CSV (*.csv)",
        )

        if not caminho:
            return

        if not caminho.lower().endswith(".csv"):
            caminho += ".csv"

        try:
            with open(caminho, "w", newline="", encoding="utf-8-sig") as arquivo:

                escritor = csv.writer(arquivo, delimiter=";")
                escritor.writerow([
                    "Nome", "Telefone", "CPF/CNPJ", "E-mail",
                    "Saldo devedor", "Última movimentação", "Status",
                ])

                for cliente in self._clientes_filtrados:

                    agr = self.agregados_por_cliente.get(cliente["id"], {})

                    ultima_mov = agr.get("ultima_movimentacao")
                    texto_ultima_mov = (
                        ultima_mov.strftime("%d/%m/%Y") if ultima_mov else ""
                    )

                    escritor.writerow([
                        cliente.get("nome", ""),
                        cliente.get("telefone", "") or "",
                        cliente.get("cpf_cnpj", "") or "",
                        cliente.get("email", "") or "",
                        f"{float(cliente.get('saldo_fiado', 0) or 0):.2f}",
                        texto_ultima_mov,
                        "Ativo" if cliente.get("ativo", True) else "Inativo",
                    ])

            informar(
                self, "Sucesso", "Lista de clientes exportada com sucesso."
            )

        except OSError as erro:
            QMessageBox.critical(self, "Erro", mensagem_de_erro(erro))
