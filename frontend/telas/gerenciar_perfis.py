from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QCheckBox,
    QFrame,
    QPushButton,
    QScrollArea,
    QWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
)

from widgets.dialogs.message_dialog import perguntar
from services.perfil_service import (
    listar_perfis,
    listar_permissoes_disponiveis,
    cadastrar_perfil,
    atualizar_perfil,
    excluir_perfil,
)
from services.worker import rodar_em_thread

from design import tokens
from utils.erros import mensagem_de_erro
from design.widgets import (
    BotaoPerigo, BotaoSucesso, CampoTexto, campo_rotulado, tabela_lista,
)


# permissão -> área, na ordem em que aparecem; o que não estiver aqui cai em "Outras"
DIA_A_DIA = "Dia a dia"

GRUPOS_PERMISSAO = {
    # perfil novo ja' vem com estas marcadas (ver novo())
    DIA_A_DIA: [
        "vendas.criar", "caixa.abrir", "caixa.movimentar",
        "fiado.receber", "clientes.cadastrar", "produtos.cadastrar",
    ],
    "Vendas": ["vendas.cancelar", "vendas.devolver", "vendas.alterar_preco"],
    "Produtos e estoque": [
        "produtos.excluir", "produtos.importar", "produtos.editar_preco",
        "estoque.ajustar", "categorias.excluir", "marcas.excluir",
    ],
    "Compras e fornecedores": ["compras.cancelar", "fornecedores.excluir"],
    "Financeiro": [
        "financeiro.ver", "bi.ver", "caixa.fechar", "fiado.corrigir",
        "contas_pagar.excluir", "categorias_despesa.excluir",
        "centros_custo.excluir", "plano_contas.excluir",
    ],
    "Clientes e dados": [
        "clientes.dados_completos", "clientes.limite_credito",
        "clientes.negativar", "clientes.lgpd",
    ],
    "Gestão": ["aprovacoes.gerenciar", "auditoria.ver"],
}


def agrupar_permissoes(chaves):
    """[(área, [chaves])] na ordem de GRUPOS_PERMISSAO; sobra vai pra "Outras"."""
    chaves = list(chaves)
    grupos = []
    for area, membros in GRUPOS_PERMISSAO.items():
        achadas = [c for c in membros if c in chaves]
        if achadas:
            grupos.append((area, achadas))
    conhecidas = {c for _, ms in grupos for c in ms}
    sobra = [c for c in chaves if c not in conhecidas]
    if sobra:
        grupos.append(("Outras", sobra))
    return grupos


class LinhaPermissao(QFrame):
    """Linha inteira clicável com texto que quebra (o QCheckBox não quebra
    linha: um rótulo longo alargava a lista e cortava o canto direito).
    Mesma interface do QCheckBox: isChecked/setChecked/toggled."""

    toggled = Signal(bool)

    def __init__(self, texto, parent=None):
        super().__init__(parent)
        self.setObjectName("linhaPermissao")
        self.setCursor(Qt.PointingHandCursor)
        self.setProperty("marcada", False)
        self.setStyleSheet(f"""
            QFrame#linhaPermissao {{
                background:{tokens.CARD}; border:1.5px solid {tokens.BORDA};
                border-radius:{tokens.RADIUS_SM}px;
            }}
            QFrame#linhaPermissao:hover {{ border-color:{tokens.BORDA_FORTE}; }}
            QFrame#linhaPermissao[marcada="true"] {{
                background:{tokens.PRIMARIA_CLARA}; border-color:{tokens.PRIMARIA};
            }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)
        self._caixa = QCheckBox()
        self._caixa.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._caixa.setFocusPolicy(Qt.NoFocus)
        self._caixa.setStyleSheet(f"""
            QCheckBox {{ background:transparent; }}
            QCheckBox::indicator {{
                width:16px; height:16px; border-radius:4px;
                border:1.5px solid {tokens.BORDA_FORTE}; background:{tokens.CARD};
            }}
            QCheckBox::indicator:checked {{
                border:1.5px solid {tokens.PRIMARIA}; background:{tokens.PRIMARIA};
            }}
        """)
        self._texto = QLabel(texto)
        self._texto.setWordWrap(True)
        self._texto.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._texto.setStyleSheet(
            f"background:transparent; border:none; font-size:{tokens.TAMANHO_BASE}px;"
            f" color:{tokens.TEXTO};")
        layout.addWidget(self._caixa, 0, Qt.AlignTop)
        layout.addWidget(self._texto, 1)
        self.setToolTip(texto)

    def isChecked(self):
        return self._caixa.isChecked()

    def setChecked(self, marcada):
        marcada = bool(marcada)
        if marcada == self._caixa.isChecked():
            return
        self._caixa.setChecked(marcada)
        self.setProperty("marcada", marcada)
        self.style().unpolish(self)
        self.style().polish(self)
        self._texto.setStyleSheet(
            f"background:transparent; border:none; font-size:{tokens.TAMANHO_BASE}px;"
            f" color:{tokens.PRIMARIA if marcada else tokens.TEXTO};"
            f" font-weight:{700 if marcada else 400};")
        self.toggled.emit(marcada)

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self.setChecked(not self.isChecked())
        super().mousePressEvent(evento)


def _estilo_link():
    return f"""
        QPushButton {{
            background:transparent; border:none; color:{tokens.PRIMARIA};
            font-size:{tokens.TAMANHO_SM}px; font-weight:700; padding:2px 4px;
        }}
        QPushButton:hover {{ text-decoration:underline; }}
    """


class PaginaPerfis(QWidget):
    """Perfil = nome + subconjunto do catalogo fixo de permissoes (ver
    app/auth/permissoes.py no backend) -- usuario comum com um perfil
    atribuido ganha so' essas acoes, sem virar admin de verdade (o perfil
    de cada pessoa se escolhe na pagina Usuarios). Fica dentro de
    Configuracoes, sem abrir janela."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.perfis = []
        self.permissoes_disponiveis = {}
        self.checkboxes = {}
        self.perfil_selecionado_id = None
        self._carregando = False

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        # ---- topo ----
        topo = QHBoxLayout()
        col_titulo = QVBoxLayout()
        col_titulo.setSpacing(2)
        titulo = QLabel("Perfis de acesso")
        titulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_XL}px; font-weight:600;
            color:{tokens.TEXTO};
        """)
        subtitulo = QLabel("Escolha o que cada tipo de funcionário pode fazer")
        subtitulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_BASE}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)
        col_titulo.addWidget(titulo)
        col_titulo.addWidget(subtitulo)
        topo.addLayout(col_titulo, 1)

        self.bt_novo = BotaoSucesso("Novo perfil", icone_nome="plus")
        self.bt_novo.setMinimumHeight(44)
        self.bt_novo.clicked.connect(self.novo)
        topo.addWidget(self.bt_novo)
        raiz.addLayout(topo)

        # ---- lista de perfis ----
        self.tabela = tabela_lista(["Perfil", "Permissões"])
        self.tabela.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabela.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabela.verticalHeader().setDefaultSectionSize(52)
        self.tabela.itemSelectionChanged.connect(self._ao_selecionar_linha)
        self.tabela.setMinimumWidth(260)

        # ---- ficha do perfil (cartão) ----
        ficha = QFrame()
        ficha.setObjectName("fichaPerfil")
        ficha.setStyleSheet(f"""
            QFrame#fichaPerfil {{
                background:{tokens.CARD}; border:1px solid {tokens.BORDA};
                border-radius:{tokens.RADIUS_LG}px;
            }}
        """)
        col_form = QVBoxLayout(ficha)
        col_form.setContentsMargins(24, 24, 24, 24)
        col_form.setSpacing(16)

        self.lbl_modo = QLabel("Novo perfil")
        self.lbl_modo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_LG}px; font-weight:600;
            color:{tokens.TEXTO};
        """)
        col_form.addWidget(self.lbl_modo)

        self.nome = CampoTexto("Ex.: Gerente, Caixa, Estoquista...", cor_foco=tokens.PRIMARIA)
        self.nome.returnPressed.connect(self.salvar)
        col_form.addWidget(campo_rotulado("Nome do perfil", self.nome))

        linha_perm = QHBoxLayout()
        linha_perm.setSpacing(8)
        self.lbl_contador = QLabel("Permissões")
        self.lbl_contador.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px;
            font-weight:700; color:{tokens.TEXTO_SECUNDARIO};
        """)
        bt_todas = QPushButton("Marcar todas")
        bt_nenhuma = QPushButton("Limpar")
        for bt, marcar in ((bt_todas, True), (bt_nenhuma, False)):
            bt.setCursor(Qt.PointingHandCursor)
            bt.setStyleSheet(_estilo_link())
            bt.clicked.connect(lambda _c=False, m=marcar: self._marcar_todas(m))
        linha_perm.addWidget(self.lbl_contador)
        linha_perm.addStretch()
        linha_perm.addWidget(bt_todas)
        linha_perm.addWidget(bt_nenhuma)
        col_form.addLayout(linha_perm)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }")

        self.painel_permissoes = QWidget()
        self.painel_permissoes.setStyleSheet("background:transparent;")
        self.layout_permissoes = QGridLayout(self.painel_permissoes)
        self.layout_permissoes.setContentsMargins(0, 0, 4, 0)
        self.layout_permissoes.setHorizontalSpacing(8)
        self.layout_permissoes.setVerticalSpacing(8)
        self.layout_permissoes.setColumnStretch(0, 1)
        self.layout_permissoes.setColumnStretch(1, 1)
        self.layout_permissoes.setAlignment(Qt.AlignTop)
        scroll.setWidget(self.painel_permissoes)
        col_form.addWidget(scroll, 1)

        # rodapé da ficha: excluir à esquerda, salvar à direita
        rodape = QHBoxLayout()
        self.bt_excluir = BotaoPerigo("Excluir perfil", icone_nome="trash-2")
        self.bt_excluir.clicked.connect(self.excluir)
        self.bt_salvar = BotaoSucesso("Salvar perfil", icone_nome="check")
        self.bt_salvar.setMinimumWidth(160)
        self.bt_salvar.clicked.connect(self.salvar)
        rodape.addWidget(self.bt_excluir)
        rodape.addStretch()
        rodape.addWidget(self.bt_salvar)
        col_form.addLayout(rodape)

        colunas = QHBoxLayout()
        colunas.setSpacing(16)
        colunas.addWidget(self.tabela, 2)
        colunas.addWidget(ficha, 5)
        raiz.addLayout(colunas, 1)

        # atalhos: Ctrl+S salva, Ctrl+N novo perfil (só com esta página em foco)
        for tecla, acao in (("Ctrl+S", self.salvar), ("Ctrl+N", self.novo)):
            atalho = QShortcut(QKeySequence(tecla), self)
            atalho.setContext(Qt.WidgetWithChildrenShortcut)
            atalho.activated.connect(acao)

        self._atualizar_modo()

    def _marcar_todas(self, marcar):
        for checkbox in self.checkboxes.values():
            checkbox.setChecked(marcar)

    def _marcar_padrao(self):
        """Perfil novo comeca com o dia a dia marcado: sem isso, quem
        recebesse o perfil deixava de vender sem ninguem perceber."""
        for chave, checkbox in self.checkboxes.items():
            checkbox.setChecked(chave in GRUPOS_PERMISSAO[DIA_A_DIA])

    def _atualizar_contador(self):
        total = len(self.checkboxes)
        marcadas = sum(c.isChecked() for c in self.checkboxes.values())
        self.lbl_contador.setText(f"Permissões  ·  {marcadas} de {total} marcadas")

    def _atualizar_modo(self):
        """Título da coluna da direita e botão Excluir conforme está
        criando um perfil novo ou editando um existente."""
        editando = self.perfil_selecionado_id is not None
        self.lbl_modo.setText("Editando perfil" if editando else "Novo perfil")
        self.bt_excluir.setVisible(editando)

    # ======================================
    # CARREGAR
    # ======================================

    def carregar(self):

        if self._carregando:
            return
        self._carregando = True
        self._definir_controles_carregando(True)

        rodar_em_thread(
            self,
            listar_permissoes_disponiveis,
            ao_sucesso=self._ao_carregar_permissoes_sucesso,
            ao_erro=self._ao_carregar_erro,
        )

    def _ao_carregar_permissoes_sucesso(self, permissoes):

        self.permissoes_disponiveis = permissoes

        while self.layout_permissoes.count():
            item = self.layout_permissoes.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.checkboxes = {}
        linha = 0
        for area, chaves in agrupar_permissoes(permissoes):
            cab = QLabel(area)
            cab.setStyleSheet(f"""
                background:transparent; font-size:{tokens.TAMANHO_XS}px; font-weight:700;
                color:{tokens.TEXTO_SECUNDARIO};
                padding-top:{0 if linha == 0 else 8}px;
            """)
            self.layout_permissoes.addWidget(cab, linha, 0, 1, 2)
            linha += 1
            for posicao, chave in enumerate(chaves):
                item = LinhaPermissao(permissoes[chave])
                item.toggled.connect(self._atualizar_contador)
                self.layout_permissoes.addWidget(item, linha, posicao % 2)
                self.checkboxes[chave] = item
                if posicao % 2 == 1:
                    linha += 1
            if len(chaves) % 2 == 1:
                linha += 1
        if self.perfil_selecionado_id is None:
            self._marcar_padrao()
        self._atualizar_contador()

        rodar_em_thread(
            self,
            listar_perfis,
            ao_sucesso=self._ao_carregar_perfis_sucesso,
            ao_erro=self._ao_carregar_erro,
            ao_finalizar=self._ao_carregar_finalizado,
        )

    def _ao_carregar_perfis_sucesso(self, perfis):

        self.perfis = perfis
        self.tabela.setRowCount(len(perfis))

        for linha, perfil in enumerate(perfis):
            self.tabela.setItem(linha, 0, QTableWidgetItem(perfil["nome"]))
            total = len(self.permissoes_disponiveis) or len(perfil["permissoes"])
            item_qtd = QTableWidgetItem(f"{len(perfil['permissoes'])} de {total}")
            item_qtd.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabela.setItem(linha, 1, item_qtd)

    def _ao_carregar_erro(self, erro):
        QMessageBox.critical(
            self, "Erro", f"Não foi possível carregar os perfis.\n{erro}"
        )

    def _ao_carregar_finalizado(self):
        self._carregando = False
        self._definir_controles_carregando(False)

    def _definir_controles_carregando(self, carregando: bool):
        self.bt_novo.setEnabled(not carregando)
        self.bt_salvar.setEnabled(not carregando)
        self.bt_excluir.setEnabled(not carregando)

    # ======================================
    # SELECIONAR / NOVO
    # ======================================

    def _ao_selecionar_linha(self):

        linha = self.tabela.currentRow()
        if linha < 0:
            return

        perfil = self.perfis[linha]
        self.perfil_selecionado_id = perfil["id"]
        self.nome.setText(perfil["nome"])

        for chave, checkbox in self.checkboxes.items():
            checkbox.setChecked(chave in perfil["permissoes"])

        self._atualizar_modo()

    def novo(self):
        self.perfil_selecionado_id = None
        self.nome.clear()
        self.tabela.clearSelection()
        self._marcar_padrao()
        self._atualizar_modo()
        self.nome.setFocus()

    # ======================================
    # SALVAR / EXCLUIR
    # ======================================

    def salvar(self):

        nome = self.nome.text().strip()
        if not nome:
            QMessageBox.warning(self, "Aviso", "Informe o nome do perfil.")
            return

        permissoes = [
            chave for chave, checkbox in self.checkboxes.items()
            if checkbox.isChecked()
        ]

        self._definir_controles_carregando(True)

        if self.perfil_selecionado_id is None:
            rodar_em_thread(
                self,
                cadastrar_perfil,
                nome,
                permissoes,
                ao_sucesso=self._ao_salvar_sucesso,
                ao_erro=self._ao_mutacao_erro,
                ao_finalizar=self._ao_carregar_finalizado,
            )
        else:
            rodar_em_thread(
                self,
                atualizar_perfil,
                self.perfil_selecionado_id,
                nome,
                permissoes,
                ao_sucesso=self._ao_salvar_sucesso,
                ao_erro=self._ao_mutacao_erro,
                ao_finalizar=self._ao_carregar_finalizado,
            )

    def _ao_salvar_sucesso(self, response):
        if response.status_code == 200:
            self.novo()
            self.carregar()
        else:
            self._exibir_erro(response)

    def excluir(self):

        if self.perfil_selecionado_id is None:
            QMessageBox.warning(self, "Aviso", "Selecione um perfil.")
            return

        resposta = perguntar(
            self, "Excluir perfil",
            f"Excluir o perfil \"{self.nome.text()}\"?", sim="Excluir perfil", nao="Cancelar")
        if resposta != QMessageBox.Yes:
            return

        self._definir_controles_carregando(True)

        rodar_em_thread(
            self,
            excluir_perfil,
            self.perfil_selecionado_id,
            ao_sucesso=self._ao_salvar_sucesso,
            ao_erro=self._ao_mutacao_erro,
            ao_finalizar=self._ao_carregar_finalizado,
        )

    def _ao_mutacao_erro(self, erro):
        QMessageBox.critical(self, "Erro", mensagem_de_erro(erro))

    def _exibir_erro(self, response):
        try:
            erro = response.json().get("detail") or str(response.json())
        except Exception:
            erro = response.text
        QMessageBox.critical(self, "Erro", mensagem_de_erro(erro))


# nome antigo (era uma janela)
GerenciarPerfisDialog = PaginaPerfis
