from telas.inicio import Inicio
from telas.pdv import PDV
from telas.vendas import Vendas
from telas.caixa import Caixa
from telas.produtos import Produtos
from telas.ajuste_estoque import AjusteEstoque
from telas.transferencia_estoque import TransferenciaEstoque
from telas.contagem_estoque import ContagemEstoque
from telas.clientes import Clientes
from telas.fornecedores import Fornecedores
from telas.relatorios import Relatorios
from telas.inteligencia_negocios import InteligenciaNegocios
from telas.contas_pagar import ContasPagar
from telas.conciliacao_bancaria import ConciliacaoBancaria
from telas.visao_geral import VisaoGeral
from telas.configuracoes import Configuracoes
from telas.caixa_bloqueado import CaixaBloqueadoDialog
from telas.abrir_caixa import AbrirCaixaWindow
from telas.trocar_senha import TrocarSenhaDialog
from telas.assinatura import DialogoPagamentoEfetuado, TelaAssinatura
from telas.boas_vindas import PASSOS, PassoAPasso
from telas.suporte import BolinhaSuporte, PainelSuporte

import os
import sys
from datetime import date

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QDialog,
    QMessageBox,
    QFrame,
    QLabel,
    QPushButton,
)

from widgets.dialogs.message_dialog import perguntar
from design import tokens
from design.icons import icone
from design.busca_rapida import BuscaRapida
from design.navegacao import BarraMenu, CHAVE_INICIO
from design.header import Header
from design.janela import pintar_barra_titulo
from design.widgets import BotaoSecundario, PilhaPaginas
from services import (
    api, atualizacao_terminal, backup_service, licenca_service, preferencias_service,
)
from services.caixa_service import caixa_aberto, abrir_caixa
from services.preferencias_service import salvar_tema_escuro
from services.worker import rodar_em_thread
from utils.formatacao import formatar_moeda
from widgets.toast import informar

# intervalo da checagem de "sem conexao com o servidor" em segundo
# plano (ver Header.definir_online) -- nao precisa ser rapido, e so'
# um indicador; 20s equilibra perceber a queda logo sem gerar trafego
# nenhum digno de nota.
_INTERVALO_CONEXAO_MS = 20_000

# checagem do status do backup (so' pra admin, ver FaixaAvisoBackup) --
# a primeira espera o launcher terminar o backup que ele dispara logo
# ao abrir, senao numa loja que ficou fechada no domingo o aviso de
# "backup atrasado" piscaria toda segunda de manha a' toa.
_ATRASO_PRIMEIRA_CHECAGEM_BACKUP_MS = 60_000
_ATRASO_CHECAGEM_TERMINAL_MS = 15_000
_INTERVALO_BACKUP_MS = 30 * 60_000
_ATRASO_CHECAGEM_LICENCA_MS = 1_500  # cedo: as boas-vindas saem daqui
_INTERVALO_LICENCA_MS = 30 * 60_000


class FaixaAvisoBackup(QFrame):
    """Faixa amarela abaixo do Header, so' pra admin, quando o backup
    nao esta protegendo a loja (issue #4: o backup ficou quebrado por
    semanas sem ninguem ver, e a loja perdeu os dados quando o
    PC-Servidor foi formatado). A mensagem vem pronta do backend
    (BackupService.alerta)."""

    ver_backups = Signal()
    TEXTO_BOTAO = "Ver backups"

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("faixaAvisoBackup")
        self.setStyleSheet(f"""
            QFrame#faixaAvisoBackup {{
                background: {tokens.ALERTA_CLARO};
                border: none;
                border-bottom: 1px solid {tokens.ALERTA};
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 8, 16, 8)
        layout.setSpacing(16)

        self.lbl_mensagem = QLabel()
        self.lbl_mensagem.setWordWrap(True)
        self.lbl_mensagem.setStyleSheet(f"""
            background: transparent; border: none;
            color: {tokens.ALERTA_TEXTO};
            font-size: {tokens.TAMANHO_SM}px; font-weight: 700;
        """)
        layout.addWidget(self.lbl_mensagem, stretch=1)

        self.bt_ver = BotaoSecundario(self.TEXTO_BOTAO)
        self.bt_ver.clicked.connect(self.ver_backups)
        layout.addWidget(self.bt_ver)

        bt_fechar = QPushButton()
        bt_fechar.setIcon(icone("x", cor=tokens.ALERTA_TEXTO, tamanho=16))
        bt_fechar.setToolTip("Esconder até a próxima checagem")
        bt_fechar.setFixedSize(28, 28)
        bt_fechar.setCursor(Qt.PointingHandCursor)
        bt_fechar.setStyleSheet("background: transparent; border: none;")
        bt_fechar.clicked.connect(self.hide)
        layout.addWidget(bt_fechar)

        self.setVisible(False)

    def definir_status(self, dados):
        alerta = dados.get("alerta") if isinstance(dados, dict) else None
        self.lbl_mensagem.setText(f"Backup: {alerta}" if alerta else "")
        self.setVisible(bool(alerta))


class FaixaAvisoAssinatura(FaixaAvisoBackup):
    """Mesma faixa, pra mensalidade do Vertex. Quem nao e' admin so' ve
    quando a venda ja' travou -- pagar nao e' com ele."""

    TEXTO_BOTAO = "Ver assinatura"

    def __init__(self, admin, parent=None):
        super().__init__(parent)
        self._admin = admin
        self.bt_ver.setVisible(admin)

    def definir_status(self, dados):
        aviso = dados.get("aviso") if isinstance(dados, dict) else None
        if not self._admin and (not aviso or dados.get("pode_vender", True)):
            aviso = None
        self.lbl_mensagem.setText(aviso or "")
        self.setVisible(bool(aviso))


# telas que exigem permissao (ver app/auth/permissoes.py); "admin" =
# so' administrador. Sem financeiro.ver o usuario e' Vendedor.
PERMISSAO_TELA = {
    "ajuste_estoque": "estoque.ajustar",
    "transferencia_estoque": "estoque.ajustar",
    "contagem_estoque": "estoque.ajustar",
    "fornecedores": "financeiro.ver",
    "contas_pagar": "financeiro.ver",
    "conciliacao_bancaria": "financeiro.ver",
    "visao_geral": "financeiro.ver",
    "relatorios": "financeiro.ver",
    "inteligencia": "bi.ver",
    "config": "admin",
    "assinatura": "admin",
}


def _carregar_busca():
    from services.cliente_service import listar_clientes
    from services.produto_service import listar_produtos
    return listar_clientes(), listar_produtos()


def pode_abrir_tela(chave):
    if chave == "pdv":
        return api.usuario_pode("vendas.criar")
    permissao = PERMISSAO_TELA.get(chave)
    if permissao is None:
        return True
    if permissao == "admin":
        return api.usuario_e_admin()
    return api.usuario_tem_permissao(permissao)


# (chave, ícone lucide, rótulo) — única fonte de verdade pra montar tanto
# os itens do menu do topo quanto o título mostrado no header.
ITENS_MENU = [
    ("dashboard", "home", "Início"),
    ("pdv", "shopping-cart", "PDV"),
    ("vendas", "file-text", "Vendas"),
    ("produtos", "package", "Produtos"),
    ("ajuste_estoque", "refresh-cw", "Ajuste de estoque"),
    ("transferencia_estoque", "store", "Transferência entre lojas"),
    ("contagem_estoque", "check", "Contagem de inventário"),
    ("clientes", "users", "Clientes"),
    ("fornecedores", "truck", "Fornecedores"),
    ("caixa", "wallet", "Caixa"),
    ("contas_pagar", "file-text", "Boletos"),
    ("conciliacao_bancaria", "credit-card", "Conciliação bancária"),
    ("visao_geral", "trending-up", "Visão geral"),
    ("relatorios", "bar-chart-2", "Relatórios"),
    ("inteligencia", "lightbulb", "Inteligência de negócios"),
    ("config", "settings", "Configurações"),
]


class PrincipalWindow(QMainWindow):

    def __init__(self, info_usuario=None, config=None):
        super().__init__()

        self.setWindowTitle("Vertex ERP")
        self.resize(1400, 800)
        # abaixo disso a sidebar e os cards cortam; telas de 1366x768 cabem
        self.setMinimumSize(1180, 680)
        # abre maximizada, igual a tela de login -- quem cria a janela
        # so' chama show(), e esse estado ja vale pra ele
        self.setWindowState(Qt.WindowMaximized)
        self.setStyleSheet(f"QMainWindow {{ background: {tokens.FUNDO}; }}")
        # barra de título do Windows na cor da faixa de abas
        pintar_barra_titulo(self, tokens.FUNDO, tokens.TEXTO)

        # info_usuario/config podem vir ja' prontos de quem chamou (ver
        # telas/login.py e telas/cadastro_inicial.py, que buscam isso
        # assincrono ANTES de construir a janela) -- None aqui so'
        # acontece em app.py, no caminho de retomar sessao/primeiro
        # acesso, que roda antes do event loop do Qt existir (nao da'
        # pra usar rodar_em_thread la', nao tem fila de eventos rodando
        # ainda pra entregar o resultado); nesses casos cai de volta
        # pro fetch sincrono de sempre.
        if info_usuario is None:
            info_usuario = api.me()
        if config is None:
            config = api.configuracoes()

        nome_usuario = info_usuario.get("nome") or "Usuário"
        cargo = api.cargo_usuario(info_usuario)

        nome_loja = config.get("nome_loja") or "Vertex ERP"
        if config.get("nome_loja"):
            self.setWindowTitle(f"Vertex ERP · {nome_loja}")

        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ======================
        # BARRA DO TOPO + ABAS DAS TELAS ABERTAS
        # ======================

        self._titulos = {chave: titulo for chave, _, titulo in ITENS_MENU}

        self.menu = BarraMenu(ITENS_MENU, pode_abrir_tela)
        self.menu.escolhida.connect(self._navegar)
        layout.addWidget(self.menu)

        # ======================
        # ÁREA CENTRAL (header + páginas)
        # ======================

        area_central = QWidget()
        layout_central = QVBoxLayout(area_central)
        layout_central.setContentsMargins(0, 0, 0, 0)
        layout_central.setSpacing(0)

        # Vertex 2.0: o cabecalho virou o bloco da direita da barra azul
        self.header = Header(
            nome_loja, nome_usuario, cargo,
            admin=info_usuario.get("admin", False),
            na_barra=True,
        )
        self.header.solicitou_logout.connect(self._fazer_logout)
        self.header.solicitou_trocar_senha.connect(self._abrir_trocar_senha)
        self.header.tema_alternado.connect(self._alternar_tema)
        self.header.solicitou_configuracoes.connect(lambda: self._navegar("config"))
        self.header.solicitou_assinatura.connect(self._abrir_assinatura)
        self.header.solicitou_ajuda.connect(self._abrir_passo_a_passo)
        self.header.solicitou_suporte.connect(self._abrir_suporte)
        self._licenca, self._nome_loja, self._suporte = {}, config.get("nome_loja") or "", None
        self.menu.anexar(self.header)

        self.faixa_backup = FaixaAvisoBackup()
        self.faixa_backup.ver_backups.connect(self._abrir_aba_backup)
        layout_central.addWidget(self.faixa_backup)

        self.faixa_assinatura = FaixaAvisoAssinatura(bool(info_usuario.get("admin")))
        self.faixa_assinatura.ver_backups.connect(self._abrir_assinatura)
        layout_central.addWidget(self.faixa_assinatura)

        self.paginas = PilhaPaginas()
        layout_central.addWidget(self.paginas, stretch=1)

        # as demais telas sao criadas so' na 1a vez que abrem (ver __getattr__):
        # criar as 17 de uma vez travava o arranque por ~5 s ("nao esta respondendo")
        self._usuario_id = info_usuario.get("id")
        self._primeiro_nome = (info_usuario.get("nome") or "").split(" ")[0]
        self._admin = bool(info_usuario.get("admin"))
        self._passo_a_passo = None

        layout.addWidget(area_central, stretch=1)

        self.bolinha = BolinhaSuporte(
            central, preferencias_service.carregar(self._usuario_id, "suporte_canto"),
        )
        self.bolinha.clicada.connect(self._abrir_suporte)
        self.bolinha.movida.connect(
            lambda canto: preferencias_service.salvar(self._usuario_id, "suporte_canto", canto)
        )

        self._exibir_pagina(CHAVE_INICIO, self.dashboard)
        # o foco inicial nao fica no 1o item do menu (sem anel de teclado ao abrir)
        central.setFocusPolicy(Qt.ClickFocus)
        QTimer.singleShot(0, central.setFocus)

        # ======================
        # ATALHOS
        # ======================

        self.atalho_pdv = QShortcut(QKeySequence("F3"), self)
        self.atalho_pdv.activated.connect(self.atalho_f3)

        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self.abrir_busca)
        self._cache_busca = ([], [])

        # ======================
        # STATUS DE CONEXAO -- checagem leve em segundo plano, so pra
        # acender/apagar o aviso do Header (ver design/header.py); cada
        # tela ja trata falha de rede na hora H sozinha, isso e so um
        # indicador de fundo pra avisar cedo quando a rede cai no meio
        # da sessao (ex.: filial perdendo conexao com o servidor da
        # matriz).
        # ======================

        self._timer_conexao = QTimer(self)
        self._timer_conexao.timeout.connect(self._checar_conexao)
        self._timer_conexao.start(_INTERVALO_CONEXAO_MS)

        # ======================
        # STATUS DO BACKUP -- so' admin ve (e so' admin pode chamar
        # GET /backup/, que e' get_current_admin)
        # ======================

        # TERMINAL (PC da filial): versao nova no servidor? oferece trocar
        # (no PC-servidor quem atualiza e' o launcher; ver atualizacao_terminal)
        QTimer.singleShot(_ATRASO_CHECAGEM_TERMINAL_MS, self._checar_atualizacao_terminal)

        self._timer_licenca = QTimer(self)
        self._timer_licenca.timeout.connect(self._checar_licenca)
        self._timer_licenca.start(_INTERVALO_LICENCA_MS)
        QTimer.singleShot(_ATRASO_CHECAGEM_LICENCA_MS, self._checar_licenca)

        if info_usuario.get("admin"):
            self._timer_backup = QTimer(self)
            self._timer_backup.timeout.connect(self._checar_backup)
            self._timer_backup.start(_INTERVALO_BACKUP_MS)
            QTimer.singleShot(
                _ATRASO_PRIMEIRA_CHECAGEM_BACKUP_MS, self._checar_backup
            )

    # ======================
    # TELAS CRIADAS SOB DEMANDA
    # ======================

    # nome do atributo (= chave da tela) -> como criar. A 1a vez que alguem
    # le self.clientes, self.pdv etc., __getattr__ cria a tela, poe na pilha
    # e liga os sinais; depois e' um atributo comum.
    _FABRICAS = {
        "dashboard": lambda s: Inicio(usuario_id=s._usuario_id),
        "pdv": lambda s: PDV(),
        "vendas": lambda s: Vendas(),
        "produtos": lambda s: Produtos(),
        "ajuste_estoque": lambda s: AjusteEstoque(),
        "transferencia_estoque": lambda s: TransferenciaEstoque(),
        "contagem_estoque": lambda s: ContagemEstoque(),
        "clientes": lambda s: Clientes(),
        "fornecedores": lambda s: Fornecedores(),
        "caixa": lambda s: Caixa(),
        "contas_pagar": lambda s: ContasPagar(),
        "conciliacao_bancaria": lambda s: ConciliacaoBancaria(),
        "visao_geral": lambda s: VisaoGeral(),
        "relatorios": lambda s: Relatorios(),
        "inteligencia": lambda s: InteligenciaNegocios(),
        "config": lambda s: Configuracoes(),
        "assinatura": lambda s: TelaAssinatura(),
    }

    def __getattr__(self, nome):
        # so' chega aqui quando o atributo normal nao existe
        fabrica = PrincipalWindow._FABRICAS.get(nome)
        if fabrica is None:
            raise AttributeError(nome)
        pagina = fabrica(self)
        setattr(self, nome, pagina)
        self.paginas.addWidget(pagina)
        self._ligar_pagina(nome, pagina)
        return pagina

    def _ajustar_estoque(self, produto):
        """Botao 'Ajustar estoque' da ficha rapida de Produtos."""
        if not pode_abrir_tela("ajuste_estoque"):
            return
        self._exibir_pagina("ajuste_estoque", self.ajuste_estoque)
        self.ajuste_estoque.definir_produto(produto)

    def _pagina(self, chave):
        return getattr(self, chave)

    def _ligar_pagina(self, nome, pagina):

        if nome == "dashboard":
            pagina.tarefa_escolhida.connect(self._abrir_tarefa)
        elif nome == "vendas":
            pagina.troca_iniciada.connect(self._iniciar_troca)
        elif nome == "produtos":
            pagina.ajustar_estoque.connect(self._ajustar_estoque)
        elif nome == "config":
            pagina.loja_atualizada.connect(
                lambda loja: self.setWindowTitle(f"Vertex ERP · {loja}")
            )

        elif nome == "assinatura":
            # pagou: a faixa e o botao do topo somem na hora
            pagina.pagina.situacao_mudou.connect(self._ao_licenca)

        # "Voltar" das telas leva pro Início
        if nome in (
            "pdv", "produtos", "vendas", "clientes", "fornecedores",
            "config", "relatorios", "contas_pagar", "visao_geral",
            "ajuste_estoque", "transferencia_estoque",
        ):
            pagina.voltar.connect(self._voltar_ao_inicio)

    # ======================
    # BUSCA RAPIDA (Ctrl K)
    # ======================

    def abrir_busca(self):
        telas = [(c, t) for c, _, t in ITENS_MENU if pode_abrir_tela(c)]
        self._busca = BuscaRapida(telas, *self._cache_busca, parent=self)
        self._busca.escolhido.connect(self._ao_escolher_busca)
        # lista de clientes/produtos chega em segundo plano; enquanto isso
        # vale o que veio da ultima vez (ou so' as telas, na primeira)
        rodar_em_thread(self, _carregar_busca, ao_sucesso=self._ao_dados_busca)
        self._busca.abrir_sobre(self)

    def _ao_dados_busca(self, dados):
        self._cache_busca = dados
        busca = getattr(self, "_busca", None)
        try:
            if busca is not None and busca.isVisible():
                busca.definir_dados(*dados)
        except RuntimeError:
            pass  # dialogo ja' fechado e destruido

    def _abrir_tarefa(self, tarefa):
        """Botao dos cartoes "Para fazer hoje": abre a tela ja' filtrada."""
        if tarefa == "fiado":
            from telas.para_fazer_hoje import PRAZO_COBRANCA_DIAS
            self._exibir_pagina("clientes", self.clientes)
            indice = self.clientes.combo_prazo.findData(PRAZO_COBRANCA_DIAS)
            if indice >= 0:
                self.clientes.combo_prazo.setCurrentIndex(indice)
            self.clientes.selecionar_status("INADIMPLENTES")
        elif tarefa == "estoque":
            self._exibir_pagina("produtos", self.produtos)
            self.produtos.selecionar_status("REPOR")
        elif tarefa == "boletos":
            self.ir_para_contas_pagar()

    def _ao_escolher_busca(self, tipo, alvo):
        if tipo == "tela":
            self._navegar(alvo)
        elif tipo == "cliente":
            self._exibir_pagina("clientes", self.clientes)
            QTimer.singleShot(0, lambda: self.clientes._abrir_ficha(alvo))
        elif tipo == "produto":
            self._exibir_pagina("produtos", self.produtos)
            self.produtos.pesquisa.setText(alvo.get("nome", ""))
            self.produtos.filtrar_produtos()

    def _checar_atualizacao_terminal(self):
        rodar_em_thread(
            self, atualizacao_terminal.versao_disponivel,
            ao_sucesso=self._ao_versao_terminal,
        )

    def _ao_versao_terminal(self, versao):
        if not versao:
            return
        resposta = perguntar(
            self, "Atualização do Vertex ERP",
            "Tem uma versão nova do Vertex para este computador "
            f"({versao}).\n\n"
            "Antes de atualizar, termine a venda que estiver aberta. O Vertex "
            "fecha e abre sozinho em poucos minutos.\n\n"
            "Se preferir, escolha \"Depois\": ele pergunta de novo na próxima "
            "vez que abrir.", sim="Atualizar agora", nao="Depois",
            padrao_sim=False)  # Enter do leitor nao pode fechar o Vertex
        if resposta == QMessageBox.Yes:
            rodar_em_thread(
                self, atualizacao_terminal.baixar_e_preparar, versao,
                ao_sucesso=self._ao_pacote_terminal,
                ao_erro=self._ao_erro_atualizacao_terminal,
            )

    def _ao_pacote_terminal(self, resultado):
        script, destino, versao = resultado
        atualizacao_terminal.iniciar_troca(script, destino, versao)
        QApplication.quit()

    def _ao_erro_atualizacao_terminal(self, erro):
        QMessageBox.warning(
            self, "Atualização do Vertex ERP",
            f"Não foi possível atualizar agora:\n{erro}\n\n"
            "O Vertex continua funcionando na versão atual.",
        )

    def _checar_backup(self):
        # sem ao_erro de proposito: servidor fora do ar ja' tem o aviso
        # proprio no Header, nao precisa de um segundo aqui
        rodar_em_thread(
            self,
            backup_service.listar_backups,
            ao_sucesso=self.faixa_backup.definir_status,
        )

    def _abrir_aba_backup(self):
        self._exibir_pagina("config", self.config)
        # forca recarregar -- a aba pode ter sido aberta antes do
        # problema aparecer, com o historico antigo ainda em cache
        self.config._backups_carregados = False
        self.config._selecionar_aba(8)

    def _checar_licenca(self):
        # sem ao_erro: servidor antigo ou fora do ar nao vira aviso de cobranca
        rodar_em_thread(
            self,
            licenca_service.consultar,
            ao_sucesso=self._ao_licenca,
        )

    def _abrir_suporte(self):
        # sem travar a janela: da' pra ler a resposta e ir fazendo na tela
        if self._suporte is not None:  # segundo clique na bolinha fecha
            self._suporte.close()
            return
        cobranca = self._admin and self._licenca.get("situacao") not in (None, "DESLIGADA", "ISENTA")
        self._suporte = PainelSuporte(
            self.bolinha, self._nome_loja, self._licenca.get("codigo") or "", cobranca,
        )
        self._suporte.finished.connect(self._suporte.deleteLater)
        self._suporte.finished.connect(lambda _: setattr(self, "_suporte", None))
        self._suporte.show()
        self._suporte.raise_()
        self._suporte.campo.setFocus()

    def _ao_licenca(self, dados):
        self._licenca = dados
        self.faixa_assinatura.definir_status(dados)
        self.header.definir_assinatura(dados)
        self._avisar_pagamento(dados)
        # boas-vindas: uma vez so', pra quem esta' comecando e parado no Inicio
        if (
            self._admin and dados.get("situacao") == "TESTE"
            and self.menu.atual == CHAVE_INICIO
            and QApplication.activeModalWidget() is None
            and not preferencias_service.carregar(self._usuario_id, "boas_vindas_vista", False)
        ):
            preferencias_service.salvar(self._usuario_id, "boas_vindas_vista", True)
            self._abrir_passo_a_passo(dados)

    def _avisar_pagamento(self, dados):
        """Uma vez por pagamento, mesmo que ele caia com o Vertex fechado
        (boleto). Guarda o ultimo vencimento visto pra saber o que mudou."""
        atual = [dados.get("plano"), dados.get("vence_em")]
        if not self._admin or not all(atual):
            return
        visto = preferencias_service.carregar(self._usuario_id, "assinatura_vista")
        if visto == atual:
            return
        pagou = bool(visto) and dados.get("situacao") == "ATIVA" and (
            visto[0] == "TESTE" or atual[1] > visto[1]
        )
        if pagou and QApplication.activeModalWidget() is not None:
            return  # no meio de outra janela: avisa na proxima conferencia
        preferencias_service.salvar(self._usuario_id, "assinatura_vista", atual)
        if pagou:
            DialogoPagamentoEfetuado(dados, self).exec()

    def _abrir_assinatura(self):
        if pode_abrir_tela("assinatura"):
            self._exibir_pagina("assinatura", self.assinatura)

    def _abrir_passo_a_passo(self, licenca=None):
        if self._passo_a_passo is not None:
            return
        dias, ate = None, ""
        if licenca:
            try:
                vence = date.fromisoformat(licenca["vence_em"])
                dias, ate = (vence - date.today()).days, vence.strftime("%d/%m/%Y")
            except (KeyError, TypeError, ValueError):
                pass
        passos = [p for p in PASSOS if pode_abrir_tela(p[0]) and self.menu.item(p[0])]
        self._passo_a_passo = PassoAPasso(
            self, self.menu, passos, self._mostrar_no_passo, dias, ate, self._primeiro_nome,
        )
        self._passo_a_passo.terminou.connect(self._fim_passo_a_passo)
        self._passo_a_passo.abrir()

    def _mostrar_no_passo(self, chave):
        # direto na tela: ir_para_pdv pergunta do caixa no meio da explicacao
        self._exibir_pagina(chave, self._pagina(chave))

    def _fim_passo_a_passo(self, chave):
        self._passo_a_passo = None
        self._navegar(chave)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        header = self.__dict__.get("header")
        if header is not None:
            header.compactar(self.width() < 1360)

    def _checar_conexao(self):
        rodar_em_thread(
            self,
            api.servidor_online,
            ao_sucesso=self.header.definir_online,
        )

    def _exibir_pagina(self, chave, pagina):

        # Vendedor chegando por atalho/botao numa tela que nao e' dele
        if not pode_abrir_tela(chave):
            return

        if chave == "dashboard":
            self.dashboard.carregar()
        elif chave == "clientes":
            self.clientes.carregar()
        elif chave == "vendas":
            self.vendas.carregar()
        elif chave == "fornecedores":
            self.fornecedores.carregar()
        elif chave == "ajuste_estoque":
            self.ajuste_estoque.carregar()
        elif chave == "transferencia_estoque":
            self.transferencia_estoque.carregar()
        elif chave == "contagem_estoque":
            self.contagem_estoque.carregar()
        elif chave == "conciliacao_bancaria":
            self.conciliacao_bancaria.carregar()
        elif chave == "assinatura":
            self.assinatura.carregar()

        self.paginas.setCurrentWidget(pagina)
        self.header.definir_titulo(self._titulos.get(chave, ""))
        self.menu.selecionar(chave)

    def _navegar(self, chave):

        despachantes = {
            "pdv": self.ir_para_pdv,
            "contas_pagar": self.ir_para_contas_pagar,
            "visao_geral": self.ir_para_visao_geral,
            "relatorios": self.ir_para_relatorios,
            "inteligencia": self.ir_para_inteligencia,
        }

        if chave in despachantes:
            despachantes[chave]()
            return

        self._exibir_pagina(chave, self._pagina(chave))

    def _voltar_ao_inicio(self):
        # "Voltar" das telas: volta pro Início
        self._navegar(CHAVE_INICIO)

    def _fazer_logout(self):

        resposta = perguntar(
            self,
            "Sair",
            "Deseja realmente encerrar a sessão?", sim="Encerrar sessão", nao="Cancelar")

        if resposta != QMessageBox.Yes:
            return

        # encerra a sessao no servidor tambem (o token roubado depois nao
        # serve mais); falha de rede nunca impede de sair
        try:
            api.post("/auth/logout", {})
        except Exception:
            pass

        api.logout()

        from telas.login import LoginWindow

        self.login_window = LoginWindow()
        self.login_window.show()
        self.close()

    def _abrir_trocar_senha(self):

        dialogo = TrocarSenhaDialog(parent=self)
        dialogo.exec()

    def _alternar_tema(self, escuro):

        # a paleta so e' lida uma vez, no arranque (ver
        # design.tokens.aplicar via app.py) -- toda tela deste
        # processo ja foi construida com as cores antigas, entao so
        # salvar a preferencia nao muda nada visualmente ate reiniciar
        salvar_tema_escuro(escuro)

        resposta = perguntar(
            self,
            "Reiniciar o Vertex ERP",
            "O tema só é aplicado depois de reiniciar o programa.\n\n"
            "Reiniciar agora?", sim="Reiniciar agora", nao="Depois")

        if resposta == QMessageBox.Yes:
            self._reiniciar_app()

    def _reiniciar_app(self):

        QApplication.instance().quit()

        # os.execv troca o processo atual pelo mesmo comando de novo --
        # forma padrao de "reiniciar" um app Python sem depender de um
        # processo externo pra relancar. Empacotado (--frozen),
        # sys.executable JA e' o VertexERP-Frontend.exe, entao chamar
        # ele sozinho basta; em modo dev, sys.executable e' o
        # interpretador python -- precisa passar o caminho de app.py
        # (sys.argv[0]) como argumento, senao o processo novo abre o
        # python sem nenhum script pra rodar.
        if getattr(sys, "frozen", False):
            comando = [sys.executable] + sys.argv[1:]
        else:
            comando = [sys.executable, sys.argv[0]] + sys.argv[1:]

        os.execv(sys.executable, comando)

    def atalho_f3(self):

        if self.paginas.currentWidget() is self.pdv:
            self.pdv.finalizar_venda()
        else:
            self.ir_para_pdv()

    def _iniciar_troca(self, credito, cliente):
        """Devolução da troca registrada na tela de Vendas -- abre o PDV
        com o valor como crédito (ver PDV.iniciar_troca)."""

        self.ir_para_pdv()

        if self.paginas.currentWidget() is self.pdv:
            self.pdv.iniciar_troca(credito, cliente)
        elif credito > 0:
            informar(
                self,
                "Troca",
                "A devolução foi registrada, mas o PDV não abriu. Devolva "
                f"{formatar_moeda(credito)} em dinheiro para a cliente.",
            )

    def ir_para_pdv(self):

        # atalhos e a troca chegam aqui sem passar pelo menu
        if not pode_abrir_tela("pdv"):
            QMessageBox.warning(
                self, "PDV", "Você não tem permissão para vender. Peça a um administrador."
            )
            return

        info = caixa_aberto()

        if info and info.get("vencido"):
            QMessageBox.warning(
                self,
                "Caixa vencido",
                "Este caixa está aberto há mais de 24 horas. Feche o caixa "
                "e abra um novo para voltar a vender.",
            )
            self._exibir_pagina("caixa", self.caixa)
            return

        if info is not None:
            self._exibir_pagina("pdv", self.pdv)
            return

        bloqueado = CaixaBloqueadoDialog(self)

        if bloqueado.exec() != QDialog.Accepted:
            return

        if not bloqueado.abrir_solicitado:
            return

        janela = AbrirCaixaWindow()

        if janela.exec() != QDialog.Accepted:
            return

        response = abrir_caixa(janela.saldo)

        if response.status_code != 200:
            try:
                erro = response.json()["detail"]
            except Exception:
                erro = response.text

            QMessageBox.warning(self, "Erro", erro)
            return

        self.caixa.carregar()
        self._exibir_pagina("pdv", self.pdv)

    def ir_para_relatorios(self):

        # "ver todas as vendas" do Inicio: Vendedor vai pra Vendas (so' as dele)
        if not pode_abrir_tela("relatorios"):
            self._exibir_pagina("vendas", self.vendas)
            return

        self.relatorios.carregar()
        self._exibir_pagina("relatorios", self.relatorios)

    def ir_para_inteligencia(self):

        self.inteligencia.carregar()
        self._exibir_pagina("inteligencia", self.inteligencia)

    def ir_para_contas_pagar(self):

        self.contas_pagar.carregar()
        self._exibir_pagina("contas_pagar", self.contas_pagar)

    def ir_para_visao_geral(self):

        self.visao_geral.carregar()
        self._exibir_pagina("visao_geral", self.visao_geral)