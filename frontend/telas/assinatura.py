from datetime import date

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from design import tokens
from design.widgets import (
    BotaoPrimario, BotaoSecundario, CampoTexto, Card, campo_rotulado,
)
from services import licenca_service
from services.worker import rodar_em_thread
from utils.erros import mensagem_de_erro
from utils.formatacao import formatar_moeda
from widgets.toast import informar

_PLANOS = {"TESTE": "Período grátis", "MENSAL": "Plano mensal", "ANUAL": "Plano anual"}


def _data(iso):
    try:
        return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return "—"


def texto_economia(mensal, anual):
    """Texto da promocao -- vazio se o anual nao sai mais barato."""
    economia = mensal * 12 - anual
    return f"Promoção: no anual você economiza {formatar_moeda(economia)}" if economia > 0 else ""


class PaginaAssinatura(QWidget):
    """Mensalidade do Vertex: situacao, planos e link de pagamento. O
    pagamento em si e' na pagina do Asaas, aberta no navegador."""

    def __init__(self, parent=None):
        super().__init__(parent)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        raiz.addWidget(self._texto("Assinatura", tokens.TAMANHO_XL, tokens.TEXTO, 600))

        self.lbl_situacao = self._texto("Carregando...", tokens.TAMANHO_LG, tokens.TEXTO, 700)
        self.lbl_detalhe = self._texto("", tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        self.bt_verificar = BotaoSecundario("Já paguei, verificar agora")
        self.bt_verificar.clicked.connect(self._verificar)

        situacao = Card()
        col = QVBoxLayout(situacao)
        col.setContentsMargins(24, 20, 24, 20)
        col.addWidget(self.lbl_situacao)
        col.addWidget(self.lbl_detalhe)
        col.addWidget(self.bt_verificar, alignment=Qt.AlignLeft)
        raiz.addWidget(situacao)

        dados = Card()
        col = QVBoxLayout(dados)
        col.setContentsMargins(24, 20, 24, 20)
        col.setSpacing(12)
        self.txt_nome = CampoTexto("Nome da loja ou do responsável")
        self.txt_documento = CampoTexto("Só números")
        self.txt_email = CampoTexto("Onde você recebe a cobrança")
        col.addWidget(campo_rotulado("Nome", self.txt_nome))
        col.addWidget(campo_rotulado("CPF ou CNPJ", self.txt_documento))
        col.addWidget(campo_rotulado("E-mail", self.txt_email))

        linha = QHBoxLayout()
        linha.setSpacing(12)
        self.bt_mensal = BotaoSecundario("Assinar mensal")
        self.bt_anual = BotaoPrimario("Assinar anual")
        self.bt_mensal.clicked.connect(lambda: self._assinar("MENSAL"))
        self.bt_anual.clicked.connect(lambda: self._assinar("ANUAL"))
        for botao in (self.bt_mensal, self.bt_anual):
            botao.setMinimumHeight(48)
            botao.setEnabled(False)
            linha.addWidget(botao, 1)
        col.addLayout(linha)
        self.lbl_economia = self._texto("", tokens.TAMANHO_SM, tokens.SUCESSO, 700)
        col.addWidget(self.lbl_economia)
        col.addWidget(self._texto(
            "O pagamento abre no navegador, por Pix, boleto ou cartão. "
            "Os dias grátis que faltam continuam valendo.",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        ))
        raiz.addWidget(dados)
        raiz.addStretch()

    @staticmethod
    def _texto(texto, tamanho, cor, peso=400):
        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"""
            background:transparent; border:none; color:{cor};
            font-size:{tamanho}px; font-weight:{peso};
        """)
        return lbl

    def carregar(self):
        rodar_em_thread(
            self, licenca_service.consultar,
            ao_sucesso=self._ao_situacao, ao_erro=self._ao_erro_situacao,
        )
        rodar_em_thread(
            self, licenca_service.planos,
            ao_sucesso=self._ao_planos, ao_erro=self._ao_erro_planos,
        )

    def _ao_erro_situacao(self, erro):
        self.lbl_situacao.setText("Situação indisponível")
        self.lbl_detalhe.setText(mensagem_de_erro(erro))

    def _ao_situacao(self, dados):
        self.lbl_situacao.setText(_PLANOS.get(dados.get("plano"), "Sem cobrança"))
        vence = _data(dados.get("vence_em"))
        self.lbl_detalhe.setText(dados.get("aviso") or f"Em dia até {vence}.")

    def _ao_planos(self, precos):
        self.bt_mensal.setText(f"Mensal · {formatar_moeda(precos['mensal'])} por mês")
        self.bt_anual.setText(f"Anual · {formatar_moeda(precos['anual'])} por ano")
        self.lbl_economia.setText(texto_economia(precos["mensal"], precos["anual"]))
        self._habilitar(True)

    def _ao_erro_planos(self, erro):
        self._habilitar(False)
        self.lbl_economia.setText("")
        informar(self, "Planos", mensagem_de_erro(erro))

    def _habilitar(self, ligado):
        self.bt_mensal.setEnabled(ligado)
        self.bt_anual.setEnabled(ligado)

    def _verificar(self):
        self.bt_verificar.setEnabled(False)
        rodar_em_thread(
            self, licenca_service.verificar,
            ao_sucesso=self._ao_verificar, ao_erro=self._ao_erro,
            ao_finalizar=self._ao_verificar_fim,
        )

    def _ao_verificar_fim(self):
        self.bt_verificar.setEnabled(True)

    def _ao_verificar(self, dados):
        self._ao_situacao(dados)
        informar(self, "Assinatura", "Situação atualizada.")

    def _assinar(self, plano):
        nome = self.txt_nome.text().strip()
        documento = self.txt_documento.text().strip()
        email = self.txt_email.text().strip()
        if not (nome and documento and email):
            informar(self, "Assinatura", "Preencha o nome, o CPF ou CNPJ e o e-mail.")
            return
        self._habilitar(False)
        rodar_em_thread(
            self, licenca_service.assinar, plano, nome, documento, email,
            ao_sucesso=self._ao_assinar, ao_erro=self._ao_erro,
            ao_finalizar=self._ao_assinar_fim,
        )

    def _ao_assinar_fim(self):
        self._habilitar(True)

    def _ao_assinar(self, url):
        QDesktopServices.openUrl(QUrl(url))
        self.lbl_detalhe.setText(
            "A fatura abriu no navegador. Depois de pagar, clique em "
            "\"Já paguei, verificar agora\"."
        )

    def _ao_erro(self, erro):
        QMessageBox.warning(self, "Assinatura", mensagem_de_erro(erro))
