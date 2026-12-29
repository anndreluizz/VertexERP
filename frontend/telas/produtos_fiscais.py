from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QTableWidgetItem,
)

from design import tokens
from design.seletor import Seletor
from design.widgets import (
    BotaoPrimario, BotaoSecundario, CampoTexto, DialogoPadrao, campo_rotulado,
    estilo_checkbox, tabela_lista, titulo_secao,
)
from services.categoria_service import listar_categorias
from services.fiscal_service import (
    listar_produtos_fiscais, preencher_produtos_fiscais,
)
from services.worker import rodar_em_thread
from utils.erros import mensagem_de_erro
from widgets.dialogs.message_dialog import perguntar
from widgets.toast import informar

CSOSN = [
    ("Não mudar", None),
    ("101 · Tributada, com crédito", "101"),
    ("102 · Tributada, sem crédito", "102"),
    ("103 · Isenta por faixa de receita", "103"),
    ("201 · Com crédito e substituição", "201"),
    ("202 · Sem crédito e com substituição", "202"),
    ("203 · Isenta e com substituição", "203"),
    ("300 · Imune", "300"),
    ("400 · Não tributada", "400"),
    ("500 · Imposto já pago por substituição", "500"),
    ("900 · Outros", "900"),
]

ORIGENS = [
    ("Não mudar", None),
    ("0 · Nacional", "0"),
    ("1 · Importado direto pela loja", "1"),
    ("2 · Importado, comprado no Brasil", "2"),
    ("3 · Nacional, 40% a 70% importado", "3"),
    ("4 · Nacional, processo básico", "4"),
    ("5 · Nacional, até 40% importado", "5"),
    ("6 · Importado direto, sem similar", "6"),
    ("7 · Comprado no Brasil, sem similar", "7"),
    ("8 · Nacional, acima de 70% importado", "8"),
]

_COLUNAS = ["Código", "Produto", "Categoria", "NCM", "CFOP", "CSOSN", "Origem", "CEST", "Falta"]


def _buscar(pedido, filtros):
    # roda na worker thread; devolve o numero do pedido pra tela ignorar
    # resposta de uma busca que ja' foi trocada por outra
    return pedido, listar_produtos_fiscais(**filtros)


class ProdutosFiscaisDialog(DialogoPadrao):
    """Preenche NCM, CFOP, CSOSN, origem e CEST de vários produtos de uma
    vez: os marcados na lista ou uma categoria inteira."""

    def __init__(self, parent=None):
        super().__init__(
            "Dados fiscais dos produtos",
            "Marque os produtos e preencha os códigos que a contadora passou",
            "file-text", tokens.PRIMARIA, tokens.PRIMARIA_CLARA,
            largura=1100, parent=parent,
        )
        self._pedido = 0

        # ---- filtros ----

        self.busca = CampoTexto("Buscar por nome, código ou NCM")
        self.categoria = Seletor()
        self.categoria.addItem("Todas as categorias", None)
        self.so_pendentes = QCheckBox("Só os que faltam")
        self.so_pendentes.setChecked(True)
        self.so_pendentes.setStyleSheet(self._estilo_check())
        filtros = QHBoxLayout()
        filtros.setSpacing(12)
        filtros.addWidget(self.busca, stretch=1)
        filtros.addWidget(self.categoria)
        filtros.addWidget(self.so_pendentes)
        self.corpo.addLayout(filtros)

        # ---- lista ----

        self.tabela = tabela_lista(_COLUNAS)
        self.tabela.setSelectionMode(QAbstractItemView.ExtendedSelection)
        cabecalho = self.tabela.horizontalHeader()
        cabecalho.setSectionResizeMode(QHeaderView.ResizeToContents)
        cabecalho.setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabela.setMinimumHeight(300)
        self.tabela.itemSelectionChanged.connect(self._atualizar_botoes)
        self.corpo.addWidget(self.tabela, stretch=1)

        self.lbl_resumo = QLabel("Carregando…")
        self.lbl_resumo.setWordWrap(True)
        self.lbl_resumo.setStyleSheet(
            f"background:transparent; font-size:{tokens.TAMANHO_SM}px; "
            f"color:{tokens.TEXTO_SECUNDARIO};"
        )
        self.corpo.addWidget(self.lbl_resumo)

        # ---- preenchimento ----

        self.corpo.addWidget(titulo_secao("Preencher"))
        self.ncm = CampoTexto("8 números")
        self.cfop = CampoTexto("Ex: 5102")
        self.cest = CampoTexto("7 números")
        self.csosn = Seletor(campo=True)
        self.origem = Seletor(campo=True)
        for combo, opcoes in ((self.csosn, CSOSN), (self.origem, ORIGENS)):
            combo.setMinimumHeight(44)
            combo.setStyleSheet(f"""
                QComboBox {{
                    border:1.5px solid {tokens.BORDA}; border-radius:{tokens.RADIUS_SM}px;
                    padding:0 12px; font-size:{tokens.TAMANHO_MD}px; color:{tokens.TEXTO};
                }}
            """)
            for rotulo, valor in opcoes:
                combo.addItem(rotulo, valor)
        linha = QHBoxLayout()
        linha.setSpacing(12)
        for rotulo, campo, peso in (
            ("NCM", self.ncm, 2), ("CFOP", self.cfop, 2), ("CSOSN", self.csosn, 3),
            ("Origem", self.origem, 3), ("CEST (se tiver)", self.cest, 2),
        ):
            linha.addWidget(campo_rotulado(rotulo, campo), peso)
        self.corpo.addLayout(linha)

        self.so_vazios = QCheckBox("Não trocar o que já está preenchido")
        self.so_vazios.setChecked(True)
        self.so_vazios.setStyleSheet(self._estilo_check())
        self.corpo.addWidget(self.so_vazios)

        self.bt_categoria = BotaoSecundario("Preencher a categoria")
        self.bt_categoria.setAutoDefault(False)
        self.bt_categoria.clicked.connect(self._preencher_categoria)
        self.bt_marcados = BotaoPrimario("Preencher os marcados")
        self.bt_marcados.setAutoDefault(False)
        self.bt_marcados.clicked.connect(self._preencher_marcados)
        self.rodape.addWidget(self.bt_categoria)
        self.definir_botoes(self.bt_marcados, texto_cancelar="Fechar")

        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(300)
        self._espera.timeout.connect(self.carregar)
        self.busca.textChanged.connect(lambda _t: self._espera.start())
        self.categoria.currentIndexChanged.connect(self.carregar)
        self.so_pendentes.toggled.connect(self.carregar)

        self._ocupado = False
        self._atualizar_botoes()
        self.ajustar_altura()

        rodar_em_thread(self, listar_categorias, ao_sucesso=self._ao_carregar_categorias)
        self.carregar()

    def _estilo_check(self):
        return estilo_checkbox() + (
            f"QCheckBox {{ background:transparent; color:{tokens.TEXTO}; "
            f"font-size:{tokens.TAMANHO_MD}px; }}"
        )

    # ======================================

    def _ao_carregar_categorias(self, categorias):
        for categoria in categorias:
            self.categoria.addItem(categoria["nome"], categoria["nome"])

    def carregar(self, *_):
        self._pedido += 1
        rodar_em_thread(
            self, _buscar, self._pedido,
            {
                "pendentes": self.so_pendentes.isChecked(),
                "busca": self.busca.text().strip(),
                "categoria": self.categoria.currentData(),
            },
            ao_sucesso=self._ao_carregar, ao_erro=self._ao_erro,
        )

    def _ao_carregar(self, resultado):
        pedido, dados = resultado
        if pedido != self._pedido:
            return

        self.tabela.setRowCount(len(dados["itens"]))
        for linha, produto in enumerate(dados["itens"]):
            valores = [
                produto["codigo"], produto["nome"], produto["categoria"],
                produto["ncm"], produto["cfop"], produto["csosn"],
                produto["origem"], produto["cest"], ", ".join(produto["faltando"]),
            ]
            for coluna, valor in enumerate(valores):
                item = QTableWidgetItem(valor or "")
                item.setToolTip(valor or "")
                self.tabela.setItem(linha, coluna, item)
            self.tabela.item(linha, 0).setData(Qt.UserRole, produto["id"])
        self.tabela.clearSelection()

        mostrados, encontrados = len(dados["itens"]), dados["encontrados"]
        texto = f"{dados['pendentes']} de {dados['total']} produtos ainda com dado faltando."
        if not encontrados:
            texto = "Nenhum produto nesse filtro. " + texto
        elif mostrados < encontrados:
            texto = f"Mostrando os primeiros {mostrados} de {encontrados}. " + texto
        self.lbl_resumo.setText(texto + " Segure Ctrl ou Shift para marcar vários.")
        self._atualizar_botoes()

    def _ids_marcados(self):
        return [
            self.tabela.item(indice.row(), 0).data(Qt.UserRole)
            for indice in self.tabela.selectionModel().selectedRows()
        ]

    def _atualizar_botoes(self):
        marcados = len(self._ids_marcados())
        self.bt_marcados.setText(
            f"Preencher {marcados} marcado{'s' if marcados != 1 else ''}"
            if marcados else "Preencher os marcados"
        )
        self.bt_marcados.setEnabled(bool(marcados) and not self._ocupado)
        self.bt_categoria.setEnabled(bool(self.categoria.currentData()) and not self._ocupado)

    # ======================================

    def _preencher_marcados(self):
        ids = self._ids_marcados()
        if ids:
            self._enviar({"produto_ids": ids})

    def _preencher_categoria(self):
        categoria = self.categoria.currentData()
        resposta = perguntar(
            self, "Preencher a categoria",
            f"Preencher todos os produtos ativos da categoria {categoria}? "
            "Vale também para os que não aparecem na lista agora.",
            sim="Preencher", nao="Cancelar",
        )
        if resposta == QMessageBox.Yes:
            self._enviar({"categoria": categoria})

    def _enviar(self, quais):
        valores = {
            "ncm": self.ncm.text().strip(), "cfop": self.cfop.text().strip(),
            "cest": self.cest.text().strip(), "csosn": self.csosn.currentData(),
            "origem": self.origem.currentData(),
        }
        # em branco = nao mudar (nunca apaga o que a loja ja' tem)
        valores = {campo: valor for campo, valor in valores.items() if valor}
        if not valores:
            QMessageBox.warning(self, "Atenção", "Preencha pelo menos um código fiscal.")
            return

        self._ocupado = True
        self._atualizar_botoes()
        rodar_em_thread(
            self, preencher_produtos_fiscais,
            {**quais, **valores, "so_vazios": self.so_vazios.isChecked()},
            ao_sucesso=self._ao_preencher, ao_erro=self._ao_erro,
            ao_finalizar=self._ao_finalizar,
        )

    def _ao_preencher(self, alterados):
        if alterados:
            informar(self, "Salvo", f"{alterados} produto(s) atualizado(s).")
        else:
            informar(self, "Nada mudou", "Esses produtos já estavam preenchidos.")
        self.carregar()

    def _ao_finalizar(self):
        self._ocupado = False
        self._atualizar_botoes()

    def _ao_erro(self, erro):
        QMessageBox.warning(self, "Dados fiscais", mensagem_de_erro(erro))
