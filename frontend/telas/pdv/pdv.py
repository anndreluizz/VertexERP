import uuid

from telas.assinatura import avisar_bloqueio
from telas.pagamento import PagamentoWindow
from telas.buscar_produto import BuscarProdutoDialog
from telas.venda_concluida import VendaConcluidaDialog
from telas.cadastro_produto import CadastroProdutoWindow
from telas.selecionar_cliente import (
    SelecionarClienteDialog,
    situacao_fiado,
    texto_situacao_cliente,
)
from widgets.dialogs.message_dialog import perguntar
from services.venda_service import (
    finalizar_venda as enviar_venda,
)
from services.worker import rodar_em_thread
from services.produto_service import (
    cadastrar_produto,
)
from services.pdv_service import buscar_produto, pesquisar_produtos
from services.caixa_service import caixa_aberto
from services.api import me, usuario_tem_permissao
from services import preferencias_service
from PySide6.QtCore import Qt, QTimer, Signal, QEvent
from PySide6.QtGui import (
    QShortcut,
    QKeySequence,
    QCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFrame,
    QScrollArea,
    QMessageBox,
)
from design import tokens
from design.animations import fade_in
from design.icons import icone_pixmap
from design.widgets import Avatar
from utils.formatacao import eh_fracionado, formatar_moeda, formatar_quantidade
from telas.pdv.carrinho import CarrinhoMixin
from telas.pdv.comum import (
    ATALHOS_PADRAO,
    LARGURA_PAINEL_RESUMO,
    _parse_data,
    _separar_multiplicador,
    pedir_peso,
)
from telas.pdv.layout import LayoutMixin
from telas.pdv.orcamento import OrcamentoMixin
from telas.pdv.sugestoes import SugestoesMixin
from telas.pdv.vendas_suspensas import VendasSuspensasMixin
from widgets.toast import informar
from utils.erros import mensagem_de_erro


class PDV(LayoutMixin, CarrinhoMixin, VendasSuspensasMixin, OrcamentoMixin, SugestoesMixin, QWidget):

    voltar = Signal()

    def __init__(self):
        super().__init__()

        self.itens = []
        # chave de idempotencia do carrinho atual (ver finalizar_venda)
        self._chave_venda = None
        self.cliente_id = None
        self.cliente_nome = None
        # troca na hora: valor da peça devolvida que abate desta venda
        # (ver iniciar_troca)
        self.credito_troca = 0.0
        self.desconto_valor = 0.0
        self.acrescimo_valor = 0.0
        self._finalizando_venda = False
        self._suspendendo_venda = False
        # destaque "ultimo item lido" -- id do produto, nao indice da
        # linha, pra continuar certo quando outra linha e' removida
        self._id_ultimo_item = None
        # (id do produto, quantidade lida, era item novo) -- pro Desfazer último
        self._ultima_adicao = None
        self._fotos_cache = {}

        _eu = me() or {}
        self._usuario_id = _eu.get("id")
        self._operador = (_eu.get("nome") or "").split(" ")[0]
        self.atalhos = self._carregar_atalhos()

        self.setStyleSheet(f"background:{tokens.FUNDO};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Cabeçalho — largura plena, acima das duas colunas.
        layout.addLayout(self._construir_cabecalho())

        # ======================
        # CORPO: carrinho fica numa área que rola se a janela for
        # baixa demais (mesma solução já usada antes pra não estourar
        # em notebooks/1366x768) — o painel de resumo financeiro +
        # botão Pagar fica de fora da rolagem, sempre visível, à
        # direita.
        # ======================

        corpo = QHBoxLayout()
        corpo.setContentsMargins(24, 4, 24, 24)
        corpo.setSpacing(24)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # sem rolagem horizontal: o conteúdo se ajusta à largura. Antes,
        # a linha de favoritos empurrava a coluna pra além da tela e
        # aparecia uma barra de rolagem embaixo do cupom, com a borda
        # direita dos cards cortada
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }")

        coluna_esquerda = QWidget()
        coluna_esquerda.setStyleSheet("background:transparent;")

        layout_esquerda = QVBoxLayout(coluna_esquerda)
        layout_esquerda.setContentsMargins(0, 0, 4, 0)
        layout_esquerda.setSpacing(16)

        # layout de caixa de loja: ultimo item em destaque, campo de
        # codigo, e a lista em formato de cupom; cliente/totais ficam
        # no painel da direita, com o TOTAL grande
        # Vertex 2.0 (prototipo): sem o cartao "ultimo item" -- o item
        # lido continua destacado na lista. Construido escondido porque
        # o carrinho ainda atualiza os rotulos dele.
        self._construir_ultimo_item().hide()
        layout_esquerda.addWidget(self._construir_campo_codigo())
        layout_esquerda.addWidget(self.lbl_status_busca)
        layout_esquerda.addWidget(self._construir_mais_vendidos())
        layout_esquerda.addWidget(self._construir_cartao_tabela(), stretch=1)

        self.tabela.setMinimumHeight(160)

        scroll.setWidget(coluna_esquerda)
        corpo.addWidget(scroll, stretch=1)

        painel_resumo = QWidget()
        painel_resumo.setFixedWidth(LARGURA_PAINEL_RESUMO)
        painel_resumo.setStyleSheet("background:transparent;")

        layout_resumo = QVBoxLayout(painel_resumo)
        layout_resumo.setContentsMargins(0, 0, 0, 0)
        layout_resumo.setSpacing(16)

        # stretch=1 pro cartão de resumo acompanhar a altura do
        # carrinho ao lado, em vez de ficar pequeno com um vão cinza
        # vazio embaixo — o conteúdo continua compacto e ancorado no
        # topo do card (ver stretch interno em _construir_cartao_resumo).
        # Vertex 2.0 (prototipo): cliente, total escuro, formas
        # coloridas, Finalizar e Cancelar
        # cliente/total/formas rolam se a janela for baixa (com o bloco de
        # desconto aberto faltavam ~130px e o Qt espremia o cartao escuro);
        # Finalizar e Cancelar ficam sempre visiveis embaixo.
        topo_resumo = QWidget()
        topo_resumo.setStyleSheet("background:transparent;")
        layout_topo = QVBoxLayout(topo_resumo)
        layout_topo.setContentsMargins(0, 0, 0, 0)
        layout_topo.setSpacing(16)
        layout_topo.addWidget(self._construir_cartao_cliente())
        layout_topo.addWidget(self._construir_cartao_resumo())
        layout_topo.addWidget(self._construir_formas_pagamento())
        layout_topo.addStretch()

        rolagem_resumo = QScrollArea()
        rolagem_resumo.setWidgetResizable(True)
        rolagem_resumo.setFrameShape(QFrame.NoFrame)
        rolagem_resumo.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rolagem_resumo.setStyleSheet(
            "QScrollArea { background:transparent; border:none; }"
            "QScrollArea > QWidget > QWidget { background:transparent; }"
        )
        rolagem_resumo.setWidget(topo_resumo)
        layout_resumo.addWidget(rolagem_resumo, stretch=1)
        layout_resumo.addWidget(self._construir_botao_pagar())
        layout_resumo.addWidget(self.bt_cancelar)

        corpo.addWidget(painel_resumo)

        layout.addLayout(corpo, stretch=1)

        layout.addWidget(self._construir_barra_atalhos())

        # ======================
        # ATALHOS DE TECLADO
        # ======================

        contexto = Qt.WidgetWithChildrenShortcut

        # Alt+1..5 abre o pagamento ja' na forma escolhida (mesma ordem dos
        # botoes). Alt, e nao so' o numero, porque o campo do codigo recebe digitos.
        from telas.pagamento import FORMAS
        self.atalhos_forma = []
        for i, (_, valor, _) in enumerate(FORMAS):
            atalho = QShortcut(QKeySequence(f"Alt+{i + 1}"), self)
            atalho.setContext(contexto)
            atalho.activated.connect(lambda v=valor: self.finalizar_venda(v))
            self.atalhos_forma.append(atalho)

        self.atalho_f4 = QShortcut(QKeySequence(self.atalhos["cadastro_rapido"]), self)
        self.atalho_f4.setContext(contexto)
        self.atalho_f4.activated.connect(self.abrir_novo_produto)

        self.atalho_esc = QShortcut(QKeySequence(self.atalhos["cancelar"]), self)
        self.atalho_esc.setContext(contexto)
        self.atalho_esc.activated.connect(self.cancelar_venda)

        # F2 (cliente) e F6 (desconto/acréscimo) não conflitam com
        # nenhum atalho existente e já têm uma ação óbvia associada —
        # F3 (pagar) continua tratado globalmente por PrincipalWindow.
        self.atalho_desfazer = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.atalho_desfazer.setContext(contexto)
        self.atalho_desfazer.activated.connect(self.desfazer_ultimo)

        self.atalho_f2 = QShortcut(QKeySequence("F2"), self)
        self.atalho_f2.setContext(contexto)
        self.atalho_f2.activated.connect(self.abrir_selecionar_cliente)

        self.atalho_f6 = QShortcut(QKeySequence("F6"), self)
        self.atalho_f6.setContext(contexto)
        self.atalho_f6.activated.connect(self._alternar_bloco_ajuste)

        self.atalho_f7 = QShortcut(QKeySequence("F7"), self)
        self.atalho_f7.setContext(contexto)
        self.atalho_f7.activated.connect(self._abrir_ajuste_acrescimo)

        # Del / + / - / setas agem no item selecionado do cupom, tanto
        # com o foco no campo de codigo (vazio) quanto na propria lista
        self.campo_codigo.installEventFilter(self)
        self._iniciar_sugestoes()
        self.tabela.installEventFilter(self)

        if self._operador:
            self.lbl_info_venda.setText(f"Operador {self._operador}")

        fade_in(self, duracao=200)

    def showEvent(self, event):
        super().showEvent(event)
        self.recarregar_atalhos()
        self.campo_codigo.setFocus()
        # as duas chamadas abaixo dependem do backend (rede) -- adiadas
        # pro próximo ciclo de eventos pra tela do PDV aparecer na hora
        # em vez de travar a troca de aba esperando a resposta.
        QTimer.singleShot(0, self.atualizar_indicador_caixa)
        QTimer.singleShot(0, self.atualizar_mais_vendidos)
        QTimer.singleShot(0, self._atualizar_contagem_suspensas)

    def _carregar_atalhos(self):
        salvo = preferencias_service.carregar(self._usuario_id, "pdv_atalhos", {})
        return {**ATALHOS_PADRAO, **(salvo or {})}

    def recarregar_atalhos(self):
        """Reflete na hora qualquer remapeamento feito em Configurações
        — chamado toda vez que a tela do PDV é reaberta, já que o
        widget nunca é recriado enquanto o app está de pé."""

        self.atalhos = self._carregar_atalhos()

        self.atalho_f4.setKey(QKeySequence(self.atalhos["cadastro_rapido"]))
        self.atalho_esc.setKey(QKeySequence(self.atalhos["cancelar"]))

        self.bt_adicionar.setText(f"Novo Produto ({self.atalhos['cadastro_rapido']})")

        self.lbl_atalho_produto_tecla.setText(self.atalhos["cadastro_rapido"])

    # ==================================================
    # INDICADOR DE CAIXA ABERTO
    # ==================================================

    def atualizar_indicador_caixa(self):

        info = caixa_aberto()

        if not info:
            self.badge_caixa.setText("Caixa fechado")
            self.badge_caixa.setStyleSheet(f"""
                background: {tokens.ERRO_CLARO}; color: {tokens.ERRO_HOVER};
                border-radius: {tokens.RADIUS_PILL}px; font-size: {tokens.TAMANHO_XS}px;
                font-weight: 700; padding: 3px 10px;
            """)
            return

        if info.get("vencido"):
            self.badge_caixa.setText("Caixa aberto há +24h — feche o caixa")
            self.badge_caixa.setStyleSheet(f"""
                background: {tokens.ERRO_CLARO}; color: {tokens.ERRO_HOVER};
                border-radius: {tokens.RADIUS_PILL}px; font-size: {tokens.TAMANHO_XS}px;
                font-weight: 700; padding: 3px 10px;
            """)
            return

        abertura = _parse_data(info.get("data_abertura"))
        hora_texto = abertura.strftime("%H:%M") if abertura else "—"

        self.badge_caixa.setText(f"Caixa aberto às {hora_texto}")
        self.badge_caixa.setStyleSheet(f"""
            background: {tokens.SUCESSO_CLARO}; color: {tokens.SECUNDARIA_HOVER};
            border-radius: {tokens.RADIUS_PILL}px; font-size: {tokens.TAMANHO_XS}px;
            font-weight: 700; padding: 3px 10px;
        """)

    # ==================================================
    # CÓDIGO DE BARRAS (campo gigante)
    # ==================================================

    def processar_codigo(self):

        self._esconder_sugestoes()
        codigo = self.campo_codigo.text().strip()

        if not codigo:
            return

        quantidade, codigo = _separar_multiplicador(codigo)

        if not codigo:
            return  # so' "3*" -- espera o codigo

        produto = buscar_produto(codigo)

        # nome em vez de codigo ("3,24*frango"): 1 achado entra direto, varios abrem a busca ja preenchida
        if produto is None and not codigo.isdigit():
            achados = pesquisar_produtos(codigo)
            if len(achados) == 1:
                produto = achados[0]
            elif achados:
                self._abrir_busca_com(self.campo_codigo.text().strip())
                self.campo_codigo.clear()
                return

        if produto is None:
            self._mostrar_status_busca(f"Produto não encontrado: {codigo}", erro=True)
            self.campo_codigo.selectAll()
            return

        if not self.adicionar_produto_ao_carrinho(produto, quantidade):
            self.campo_codigo.selectAll()
            return

        self.campo_codigo.clear()

    def _atualizar_multiplicador(self, texto):

        quantidade, _ = _separar_multiplicador(texto.strip())
        tem_multiplicador = "*" in texto and quantidade > 1

        self.lbl_multiplicador.setText(f"× {quantidade}")
        self.lbl_multiplicador.setVisible(tem_multiplicador)

    def _mostrar_status_busca(self, texto, erro):

        cor = tokens.ERRO if erro else tokens.SECUNDARIA
        self.lbl_status_busca.setStyleSheet(f"""
            background:transparent; color:{cor};
            font-size:{tokens.TAMANHO_SM}px; font-weight:700;
        """)
        self.lbl_status_busca.setText(texto)
        self.lbl_status_busca.setVisible(True)

        QTimer.singleShot(
            2500,
            lambda: (
                (self.lbl_status_busca.setText(""), self.lbl_status_busca.setVisible(False))
                if self.lbl_status_busca.text() == texto else None
            ),
        )

    # ==================================================
    # BUSCAR PRODUTO - sugestoes no campo (sugestoes.py); nome com varios
    # achados abre o modal de pesquisa
    # ==================================================

    def _abrir_busca_com(self, texto_inicial):

        dialog = BuscarProdutoDialog(self, texto_inicial)
        dialog.produto_selecionado.connect(
            self.adicionar_produto_ao_carrinho
        )
        dialog.exec()

    def adicionar_produto_ao_carrinho(self, produto, quantidade):

        unidade = produto.get("unidade") or "UN"

        if eh_fracionado(unidade):
            # "0,350*codigo" ja traz o peso; codigo puro abre a janela
            if not isinstance(quantidade, float):
                quantidade = pedir_peso(self, produto, quantidade if quantidade > 1 else 0)
                if quantidade is None:
                    return False
        elif isinstance(quantidade, float):
            self._mostrar_status_busca(
                f"{produto['nome']} é vendido por unidade — sem vírgula.", erro=True
            )
            return False

        item_existente = next(
            (item for item in self.itens if item["id"] == produto["id"]),
            None,
        )

        no_carrinho = item_existente["quantidade"] if item_existente else 0
        estoque = produto.get("estoque")

        # estoque None = dado nao veio junto (nao deveria acontecer,
        # mas nao trava a venda por causa disso - so pula a checagem)
        if estoque is not None and round(no_carrinho + quantidade, 3) > estoque:

            if estoque <= 0:
                mensagem = f"{produto['nome']} está sem estoque disponível."
            elif no_carrinho > 0:
                mensagem = (
                    f"Estoque insuficiente de {produto['nome']} — "
                    f"disponível: {formatar_quantidade(estoque, unidade)}, "
                    f"já no carrinho: {formatar_quantidade(no_carrinho, unidade)}."
                )
            else:
                mensagem = (
                    f"Estoque insuficiente de {produto['nome']} — "
                    f"disponível: {formatar_quantidade(estoque, unidade)}."
                )

            self._mostrar_status_busca(mensagem, erro=True)
            return False

        self._ultima_adicao = (produto["id"], quantidade, item_existente is None)

        if item_existente:
            item_existente["quantidade"] = round(item_existente["quantidade"] + quantidade, 3)
        else:
            self.itens.append(
                {
                    "id": produto["id"],
                    "codigo": produto["codigo"],
                    "nome": produto["nome"],
                    "preco": float(produto["preco"]),
                    "quantidade": quantidade,
                    "unidade": unidade,
                    "estoque": estoque,
                    "tem_foto": produto.get("tem_foto", False),
                }
            )

        self._id_ultimo_item = produto["id"]
        self.atualizar_tabela()
        return True

    # ==================================================
    # NOVO PRODUTO (F4) - cadastro completo sem sair do PDV
    # ==================================================

    def abrir_novo_produto(self):

        dialog = CadastroProdutoWindow()

        if dialog.exec() != QDialog.Accepted:
            return

        response = cadastrar_produto(dialog.dados)

        if response.status_code != 201:
            try:
                erro = response.json()["detail"]
            except Exception:
                erro = response.text
            QMessageBox.critical(self, "Erro", mensagem_de_erro(erro))
            return

        produto_criado = response.json()

        # a resposta do cadastro vem no formato "cru" (preco_venda) --
        # o carrinho espera o formato do PDV (preco), entao rebusca
        # pelo codigo pra pegar exatamente o mesmo shape que a busca/scanner usa
        codigo = (
            produto_criado.get("codigo_barras")
            or produto_criado.get("codigo")
        )

        produto = buscar_produto(codigo)

        if produto is None:
            return

        self.adicionar_produto_ao_carrinho(produto, 1)
        self._mostrar_status_busca(
            f"Produto cadastrado e adicionado: {produto['nome']}",
            erro=False,
        )

    # ==================================================
    # CLIENTE (opcional, vale pra qualquer forma de pagamento)
    # ==================================================

    def abrir_selecionar_cliente(self):

        dialogo = SelecionarClienteDialog(self)
        dialogo.cliente_selecionado.connect(self.definir_cliente)
        dialogo.exec()

    def definir_cliente(self, cliente):

        self.cliente_id = cliente["id"]
        self.cliente_nome = cliente["nome"]

        self.lbl_cliente.setText(cliente["nome"])
        self.lbl_cliente.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO};
            font-size:{tokens.TAMANHO_MD}px; font-weight:700;
        """)
        self.lbl_cliente_info.setText(texto_situacao_cliente(cliente))
        cor = {"erro": tokens.ERRO, "alerta": tokens.ALERTA_TEXTO, "sucesso": tokens.SUCESSO}.get(
            situacao_fiado(cliente)[1], tokens.TEXTO_SECUNDARIO)
        self.lbl_cliente_info.setStyleSheet(f"""
            background:transparent; color:{cor};
            font-size:{tokens.TAMANHO_XS}px; font-weight:700;
        """)
        self.bt_selecionar_cliente.setText("Trocar  F2")
        self.bt_limpar_cliente.setVisible(True)

        self.lbl_icone_cliente.setPixmap(Avatar(cliente["nome"], 32).grab())
        self._mostrar_limite_cliente(cliente, cor if cor != tokens.TEXTO_SECUNDARIO else tokens.PRIMARIA)

    def _mostrar_limite_cliente(self, cliente, cor):
        saldo = float((cliente.get("_agr") or {}).get("saldo_devedor", 0) or 0)
        limite = float(cliente.get("limite_credito") or 0)
        if limite <= 0:
            self.barra_limite_cliente.hide()
            return
        self.barra_limite_cliente.definir(max(0.0, min(100.0, saldo / limite * 100)), cor)
        self.barra_limite_cliente.show()

    def limpar_cliente(self):

        self.cliente_id = None
        self.cliente_nome = None

        self.barra_limite_cliente.hide()
        self.lbl_icone_cliente.setPixmap(icone_pixmap("users", cor=tokens.TEXTO_TERCIARIO, tamanho=16))

        self.lbl_cliente.setText("Balcão (sem cliente)")
        self.lbl_cliente.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO_SECUNDARIO};
            font-size:{tokens.TAMANHO_MD}px; font-weight:700;
        """)
        self.lbl_cliente_info.setText("Para fiado, escolha um cliente")
        self.lbl_cliente_info.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO_TERCIARIO};
            font-size:{tokens.TAMANHO_XS}px; font-weight:700;
        """)
        self.bt_selecionar_cliente.setText("Escolher  F2")
        self.bt_limpar_cliente.setVisible(False)

    # ==================================================
    # DESCONTO / ACRÉSCIMO
    # ==================================================

    def _alternar_bloco_ajuste(self):
        self.bloco_ajuste.setVisible(not self.bloco_ajuste.isVisible())
        if self.bloco_ajuste.isVisible():
            self.campo_desconto.setFocus()
            self.campo_desconto.selectAll()

    def _abrir_ajuste_acrescimo(self):
        # sempre abre (nao alterna) -- F7 e' "eu quero mexer no
        # acrescimo agora", nao "esconde se ja tiver aberto"
        self.bloco_ajuste.setVisible(True)
        self.campo_acrescimo.setFocus()
        self.campo_acrescimo.selectAll()

    # ==================================================
    # TECLADO NO CUPOM (Del / + / - / setas)
    # ==================================================

    def eventFilter(self, origem, evento):

        if (
            origem is self.campo_codigo
            and evento.type() == QEvent.KeyPress
            and self._tratar_tecla_sugestoes(evento)
        ):
            return True

        if evento.type() != QEvent.KeyPress or not self.itens:
            return super().eventFilter(origem, evento)

        tecla = evento.key()
        no_campo = origem is self.campo_codigo
        campo_vazio = not self.campo_codigo.text().strip()

        if tecla in (Qt.Key_Up, Qt.Key_Down):
            linha = self._linha_selecionada()
            passo = -1 if tecla == Qt.Key_Up else 1
            nova = max(0, min(len(self.itens) - 1, linha + passo))
            self.tabela.selectRow(nova)
            self._id_ultimo_item = self.itens[nova]["id"]
            self._atualizar_ultimo_item()
            return True

        # no campo de codigo, Del/+/- so' valem com o campo vazio --
        # com texto, sao edicao normal do que esta' sendo digitado
        if no_campo and not campo_vazio:
            return super().eventFilter(origem, evento)

        if tecla == Qt.Key_Delete:
            self.remover_item(self._linha_selecionada())
            return True

        if tecla == Qt.Key_Plus:
            self.alterar_quantidade(self._linha_selecionada(), 1)
            return True

        if tecla == Qt.Key_Minus:
            self.alterar_quantidade(self._linha_selecionada(), -1)
            return True

        return super().eventFilter(origem, evento)

    # ==================================================
    # CANCELAR VENDA
    # ==================================================

    def cancelar_venda(self):

        # carrinho vazio mas com troca pendente: cancelar também precisa
        # tirar o crédito, senão ele iria pra venda do próximo cliente
        if not self.itens and not self.credito_troca:
            return

        resposta = perguntar(
            self,
            "Cancelar venda",
            "Deseja cancelar esta venda?", sim="Cancelar venda", nao="Voltar", padrao_sim=False)

        if resposta == QMessageBox.No:
            return

        if self.credito_troca > 0:
            informar(
                self,
                "Troca",
                "A devolução já foi registrada. Como a cliente não levou "
                f"outra peça, devolva {formatar_moeda(self.credito_troca)} "
                "em dinheiro para ela.",
            )

        self.limpar_venda()

    def iniciar_troca(self, credito, cliente=None):
        """Chamado pela tela de Vendas depois de registrar a devolução
        da troca: o valor devolvido vira crédito desta venda (entra
        como dinheiro já recebido no pagamento). Crédito 0 = o valor já
        foi abatido do fiado, a peça nova é uma venda comum."""

        if self.itens:
            self.limpar_venda()

        self.credito_troca = round(credito, 2)
        self.badge_troca.setText(f"Troca: crédito de {formatar_moeda(credito)}")
        self.badge_troca.setVisible(self.credito_troca > 0)

        if cliente and cliente.get("id"):
            self.definir_cliente(cliente)

        self.campo_codigo.setFocus()

    def limpar_venda(self):

        self.credito_troca = 0.0
        self.badge_troca.setVisible(False)

        self._chave_venda = None
        self.itens.clear()
        self._id_ultimo_item = None
        self._ultima_adicao = None
        self._atualizar_ultimo_item()

        self.tabela.setRowCount(0)
        self.pilha_carrinho.setCurrentWidget(self.pilha_carrinho.widget(0))

        self.limpar_cliente()

        self.campo_desconto.setText("")
        self.campo_acrescimo.setText("")
        self.bloco_ajuste.setVisible(False)

        self.lbl_itens_valor.setText("0 itens")
        self.lbl_itens_tabela.setText("0 itens")
        self.lbl_subtotal_valor.setText(formatar_moeda(0))
        self.lbl_desconto_valor.setText(formatar_moeda(0))
        self.lbl_acrescimo_valor.setText(formatar_moeda(0))
        self.lbl_desconto_valor.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO};
            font-size:{tokens.TAMANHO_SM}px; font-weight:700;
        """)
        self.lbl_acrescimo_valor.setStyleSheet(f"""
            background:transparent; color:{tokens.TEXTO};
            font-size:{tokens.TAMANHO_SM}px; font-weight:700;
        """)

        self.total.setText("R$ 0,00")

        self.campo_codigo.setFocus()

    def _ignorar_erro(self, erro):
        pass

    # ==================================================
    # FINALIZAR VENDA (PAGAR - F3)
    # ==================================================

    def finalizar_venda(self, forma=None):
        """forma: "DINHEIRO"/"PIX"/... quando veio de um botao de forma do
        painel (abre o pagamento ja' nela); clicked() manda bool -> ignora."""
        forma = forma if isinstance(forma, str) else None

        # Trava de reentrância: bloqueia clique duplo no botão e F3
        # repetido (o atalho global em principal.py chama este mesmo
        # método) enquanto uma venda já está em andamento -- sem isso,
        # um duplo clique durante a resposta lenta do servidor (ex.:
        # modo Terminal, multi-dispositivo) podia disparar duas vendas
        # pro mesmo carrinho.
        if self._finalizando_venda:
            return

        if not self.itens:
            QMessageBox.warning(
                self,
                "Aviso",
                "Nenhum produto foi adicionado."
            )

            return

        total = self._recalcular_totais()

        if self._total_bruto < 0:
            QMessageBox.warning(
                self,
                "Aviso",
                "O desconto não pode ser maior que o total da venda."
            )
            return

        # mesma regra do backend (venda_service.DESCONTO_LIVRE): avisa antes
        # de abrir o pagamento, e nao depois de o cliente ja' ter pago
        desconto_liquido = round(self.desconto_valor - self.acrescimo_valor, 2)
        subtotal = self._total_bruto + self.desconto_valor - self.acrescimo_valor
        if (
            desconto_liquido > subtotal * 0.10 + 0.005
            and not usuario_tem_permissao("vendas.alterar_preco")
        ):
            QMessageBox.warning(
                self,
                "Aviso",
                "Desconto acima de 10% precisa de autorização. Peça a um "
                "administrador ou diminua o desconto."
            )
            return

        # PagamentoWindow e' so' local (forma de pagamento, troco...),
        # sem chamada de rede -- fica sincrono/modal mesmo, so' a
        # submissao da venda em si (dali pra baixo) vai pra thread.
        tela = PagamentoWindow(
            total,
            self.itens,
            cliente_id=self.cliente_id,
            cliente_nome=self.cliente_nome,
            desconto=self.desconto_valor,
            acrescimo=self.acrescimo_valor,
            credito_troca=self.credito_troca,
        )
        if forma:
            tela.selecionar_forma(forma)

        if tela.exec() != QDialog.Accepted:
            return

        # sem UI otimista aqui de proposito: venda envolve dinheiro e
        # baixa de estoque de verdade no servidor, nao tem "desfazer"
        # seguro no cliente -- a tela so' mostra "venda concluida"
        # depois que o 201 realmente voltar.
        self._finalizando_venda = True
        self.bt_pagar.setEnabled(False)
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))

        self._venda_pagamento_tela = tela
        self._venda_total_em_andamento = total

        # Mesma chave em todo reenvio deste carrinho: se a resposta se
        # perder (timeout/rede) e o caixa clicar de novo, o backend
        # devolve a venda ja gravada em vez de vender duas vezes. So'
        # zera quando a venda deu certo ou o servidor RECUSOU de vez
        # (ver _ao_venda_sucesso).
        if self._chave_venda is None:
            self._chave_venda = uuid.uuid4().hex

        rodar_em_thread(
            self,
            enviar_venda,
            chave_idempotencia=self._chave_venda,
            itens=self.itens,
            forma_pagamento=tela.forma_pagamento,
            cliente_id=tela.cliente_id,
            desconto=desconto_liquido,
            observacao=tela.observacao.text().strip() or None,
            data_vencimento=None,
            forma_pagamento_2=tela.forma_pagamento_2,
            valor_forma_2=(
                tela.valor_forma_2 if tela.forma_pagamento_2 else None
            ),
            troco=tela.troco() if tela.troco() > 0 else None,
            ao_sucesso=self._ao_venda_sucesso,
            ao_erro=self._ao_venda_erro,
            ao_finalizar=self._ao_venda_finalizada,
        )

    def _ao_venda_sucesso(self, response):

        tela = self._venda_pagamento_tela
        total = self._venda_total_em_andamento

        if response.status_code == 201:

            venda_criada = response.json()

            concluida = VendaConcluidaDialog(
                venda_criada["id"],
                total,
                self.itens,
                tela.forma_pagamento,
                cliente_nome=tela.cliente_nome,
                forma_pagamento_2=tela.forma_pagamento_2,
                valor_forma_2=tela.valor_forma_2,
                parent=self,
            )
            concluida.exec()

            sobra_troca = round(self.credito_troca - total, 2)
            if sobra_troca > 0:
                informar(
                    self,
                    "Troca",
                    f"A peça nova saiu mais barata. Devolva R$ "
                    f"{formatar_moeda(sobra_troca).replace('R$', '').strip()} "
                    "em dinheiro para a cliente.",
                )

            self.limpar_venda()

        elif response.status_code == 402:

            # assinatura vencida: nada foi gravado e o carrinho fica como esta'
            self._chave_venda = None
            avisar_bloqueio(self, no_carrinho=True)

        else:

            # o servidor respondeu e recusou (estoque, preco, caixa
            # fechado...): nada foi gravado, a proxima tentativa (talvez
            # com o carrinho corrigido) e' uma venda nova
            self._chave_venda = None

            try:
                erro = response.json()

                if isinstance(erro, dict):
                    erro = erro.get(
                        "detail",
                        str(erro)
                    )

            except Exception:
                erro = response.text

            QMessageBox.critical(
                self,
                "Erro",
                f"Erro ao finalizar a venda.\n\n{erro}"
            )

    def _ao_venda_erro(self, erro):

        # sem resposta do servidor (timeout, rede): a venda PODE ter
        # sido gravada. A chave continua a mesma, entao tentar de novo
        # e' seguro -- nao vende duas vezes.
        QMessageBox.critical(
            self,
            "Erro",
            f"{erro}\n\nSe a venda já tiver sido registrada, tentar de "
            "novo não vai duplicar."
        )

    def _ao_venda_finalizada(self):

        self._finalizando_venda = False
        self.bt_pagar.setEnabled(True)
        QApplication.restoreOverrideCursor()
        self._venda_pagamento_tela = None
        self._venda_total_em_andamento = None
