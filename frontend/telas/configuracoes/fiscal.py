from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMessageBox, QScrollArea, QVBoxLayout, QWidget,
)

from design import tokens
from design.seletor import Seletor
from design.widgets import (
    BotaoPrimario, BotaoSecundario, CampoTexto, campo_rotulado,
    grade_formulario, titulo_secao,
)
from services import preferencias_service
from services.fiscal_service import (
    buscar_loja_fiscal, listar_produtos_fiscais, salvar_loja_fiscal,
)
from services.loja_service import listar_lojas
from services.worker import rodar_em_thread
from telas.produtos_fiscais import ProdutosFiscaisDialog
from utils.erros import mensagem_de_erro
from widgets.fields.cpf_field import formatar_cpf_cnpj
from widgets.toast import informar

REGIMES = [
    ("Escolha", None),
    ("Simples Nacional", "SIMPLES"),
    ("Simples Nacional, acima do limite", "SIMPLES_EXCESSO"),
    ("Regime normal (Lucro Presumido ou Real)", "NORMAL"),
    ("MEI", "MEI"),
]

# campo -> (rótulo, exemplo, linha, coluna)
_CAMPOS = {
    "razao_social": ("Razão social", "Como está no CNPJ", 0, 0),
    "nome_fantasia": ("Nome fantasia", "Nome da loja", 0, 1),
    "cnpj": ("CNPJ", "00.000.000/0000-00", 1, 0),
    "inscricao_estadual": ("Inscrição estadual", "Só números", 1, 1),
    "cep": ("CEP", "00000-000", 3, 0),
    "logradouro": ("Rua", "Ex: Avenida Brasil", 3, 1),
    "numero": ("Número", "Ex: 100", 4, 0),
    "complemento": ("Complemento", "Opcional", 4, 1),
    "bairro": ("Bairro", "", 5, 0),
    "municipio": ("Cidade", "", 5, 1),
    "uf": ("Estado (sigla)", "Ex: AM", 6, 0),
}


def _texto(cor, tamanho, negrito=False):
    lbl = QLabel()
    lbl.setWordWrap(True)
    lbl.setStyleSheet(
        f"background:transparent; border:none; font-size:{tamanho}px; color:{cor};"
        + (" font-weight:700;" if negrito else "")
    )
    return lbl


def _carregar_lojas_e_resumo():
    # roda na worker thread
    return listar_lojas(), listar_produtos_fiscais(limit=1)


class PaginaFiscal(QWidget):
    """Seção Nota fiscal de Configurações: dados da empresa que emite e o
    quanto falta nos produtos. Só aparece com a nota fiscal ligada no
    servidor (fiscal_ligado)."""

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background:transparent;")

        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setStyleSheet("QScrollArea { background:transparent; border:none; }")
        conteudo = QWidget()
        conteudo.setMaximumWidth(880)
        rolagem.setWidget(conteudo)
        externo.addWidget(rolagem)

        layout = QVBoxLayout(conteudo)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(16)

        titulo = _texto(tokens.TEXTO, 28, True)
        titulo.setText("Nota fiscal")
        descricao = _texto(tokens.TEXTO_SECUNDARIO, 15)
        descricao.setText(
            "Dados da empresa e dos produtos que vão na nota. "
            "Peça para a contadora conferir."
        )
        layout.addWidget(titulo)
        layout.addWidget(descricao)

        # ---- produtos ----

        cartao_produtos, corpo_produtos = self._cartao()
        linha = QHBoxLayout()
        self.lbl_produtos = _texto(tokens.TEXTO, tokens.TAMANHO_MD, True)
        self.lbl_produtos.setText("Carregando os produtos…")
        self.bt_produtos = BotaoSecundario("Conferir produtos")
        self.bt_produtos.clicked.connect(self._abrir_produtos)
        linha.addWidget(self.lbl_produtos, stretch=1)
        linha.addWidget(self.bt_produtos)
        corpo_produtos.addLayout(linha)
        layout.addWidget(cartao_produtos)

        # ---- empresa ----

        cartao, corpo = self._cartao()

        self.combo_loja = Seletor(campo=True)
        self.combo_regime = Seletor(campo=True)
        for combo in (self.combo_loja, self.combo_regime):
            combo.setMinimumHeight(44)
            combo.setCursor(Qt.PointingHandCursor)
            combo.setStyleSheet(f"""
                QComboBox {{
                    border:1.5px solid {tokens.BORDA}; border-radius:{tokens.RADIUS_SM}px;
                    padding:0 12px; font-size:{tokens.TAMANHO_MD}px; color:{tokens.TEXTO};
                }}
            """)
        for rotulo, valor in REGIMES:
            self.combo_regime.addItem(rotulo, valor)
        self.combo_loja.currentIndexChanged.connect(self._carregar_loja)
        corpo.addWidget(campo_rotulado("Loja", self.combo_loja))

        self.campos = {}
        itens = [(campo_rotulado("Regime tributário", self.combo_regime), 2, 0, 1, 2)]
        for nome, (rotulo, exemplo, lin, col) in _CAMPOS.items():
            self.campos[nome] = CampoTexto(exemplo)
            itens.append((campo_rotulado(rotulo, self.campos[nome]), lin, col))
        corpo.addWidget(titulo_secao("Empresa e endereço"))
        corpo.addLayout(grade_formulario(*itens))

        self.lbl_faltando = _texto(tokens.TEXTO_SECUNDARIO, tokens.TAMANHO_SM)
        self.bt_salvar = BotaoPrimario("Salvar dados da empresa")
        self.bt_salvar.setMinimumHeight(44)
        self.bt_salvar.setEnabled(False)
        self.bt_salvar.clicked.connect(self._salvar)
        rodape = QHBoxLayout()
        rodape.addWidget(self.lbl_faltando, stretch=1)
        rodape.addWidget(self.bt_salvar)
        corpo.addLayout(rodape)
        layout.addWidget(cartao)
        layout.addStretch()

    def _cartao(self):
        cartao = QFrame()
        cartao.setObjectName("cartaoFiscal")
        cartao.setStyleSheet(f"""
            QFrame#cartaoFiscal {{
                background:{tokens.CARD}; border-radius:{tokens.RADIUS_LG}px;
                border:1px solid {tokens.BORDA};
            }}
        """)
        corpo = QVBoxLayout(cartao)
        corpo.setContentsMargins(24, 20, 24, 20)
        corpo.setSpacing(16)
        return cartao, corpo

    # ======================================

    def carregar(self):
        rodar_em_thread(
            self, _carregar_lojas_e_resumo,
            ao_sucesso=self._ao_carregar, ao_erro=self._ao_erro,
        )

    def _ao_carregar(self, resultado):
        lojas, resumo = resultado
        self._mostrar_resumo(resumo)

        escolhida = self.combo_loja.currentData() or preferencias_service.carregar_loja_id()
        self.combo_loja.blockSignals(True)
        self.combo_loja.clear()
        for loja in lojas:
            self.combo_loja.addItem(loja["nome"], loja["id"])
        self.combo_loja.setCurrentIndex(max(self.combo_loja.findData(escolhida), 0) if lojas else -1)
        self.combo_loja.blockSignals(False)
        self._carregar_loja()

    def _mostrar_resumo(self, resumo):
        total, pendentes = resumo["total"], resumo["pendentes"]
        if not total:
            texto = "Nenhum produto cadastrado ainda."
        elif pendentes:
            texto = f"{pendentes} de {total} produtos sem todos os dados fiscais"
        else:
            texto = f"Todos os {total} produtos estão com os dados fiscais"
        self.lbl_produtos.setText(texto)

    def _carregar_loja(self, *_):
        # enquanto a loja nova nao chega, salvar gravaria os dados da
        # loja anterior nela
        self.bt_salvar.setEnabled(False)
        if self.combo_loja.currentData() is None:
            return
        rodar_em_thread(
            self, buscar_loja_fiscal, self.combo_loja.currentData(),
            ao_sucesso=self._mostrar_loja, ao_erro=self._ao_erro,
        )

    def _mostrar_loja(self, dados):
        if dados["loja_id"] != self.combo_loja.currentData():
            return  # trocou de loja antes da resposta chegar
        for nome, campo in self.campos.items():
            campo.setText(dados.get(nome) or "")
        cnpj = dados.get("cnpj") or ""
        if cnpj.isdigit():
            self.campos["cnpj"].setText(formatar_cpf_cnpj(cnpj))
        self.combo_regime.setCurrentIndex(max(self.combo_regime.findData(dados.get("regime")), 0))
        self._mostrar_faltando(dados["faltando"])
        self.bt_salvar.setEnabled(True)

    def _mostrar_faltando(self, faltando):
        self.lbl_faltando.setText(
            "Ainda falta: " + ", ".join(faltando) + "." if faltando
            else "Dados da empresa completos."
        )

    def _salvar(self):
        dados = {nome: campo.text().strip() or None for nome, campo in self.campos.items()}
        dados["regime"] = self.combo_regime.currentData()
        self.bt_salvar.setEnabled(False)
        rodar_em_thread(
            self, salvar_loja_fiscal, self.combo_loja.currentData(), dados,
            ao_sucesso=self._ao_salvar, ao_erro=self._ao_erro_salvar,
        )

    def _ao_salvar(self, dados):
        self._mostrar_loja(dados)
        informar(self, "Salvo", "Dados da empresa salvos.")

    def _ao_erro_salvar(self, erro):
        self.bt_salvar.setEnabled(True)
        self._ao_erro(erro)

    def _ao_erro(self, erro):
        QMessageBox.warning(self, "Nota fiscal", mensagem_de_erro(erro))

    def _abrir_produtos(self):
        ProdutosFiscaisDialog(parent=self).exec()
        self.carregar()
