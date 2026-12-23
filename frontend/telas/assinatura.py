from datetime import date

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QScrollArea, QVBoxLayout, QWidget,
)

from design import tokens
from design.icons import icone_pixmap
from design.widgets import (
    Badge, BotaoPrimario, BotaoSecundario, CampoTexto, Card, DialogoPadrao, campo_rotulado,
)
from services import licenca_service
from services.api import configuracoes, usuario_e_admin
from services.worker import rodar_em_thread
from utils.erros import mensagem_de_erro
from utils.formatacao import formatar_moeda
from widgets.dialogs.message_dialog import perguntar
from widgets.toast import informar

_PLANOS = {"MENSAL": "Plano mensal", "ANUAL": "Plano anual"}
_PERIODO = {"MENSAL": "mês", "ANUAL": "ano"}
# depois de abrir a fatura: pergunta sozinho ao servidor se ja' foi paga
_ESPERA_PAGAMENTO_MS = 5 * 1000
_CONSULTAS_PAGAMENTO = 360  # 30 min; depois disso o backend segue conferindo
_INCLUI = (
    "Todos os recursos do Vertex",
    "Vendas, estoque, caixa e fiado",
    "Atualizações incluídas",
)


def _data(iso):
    try:
        return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return "—"


def texto_economia(mensal, anual):
    """Selo da promocao -- vazio se o anual nao sai mais barato."""
    economia = mensal * 12 - anual
    return f"Promoção: economize {formatar_moeda(economia)}" if economia > 0 else ""


def resumo_situacao(dados, hoje=None):
    """(selo, variante do selo, titulo, detalhe) do cartao do topo."""
    situacao = dados.get("situacao")
    vence = _data(dados.get("vence_em"))
    plano = _PLANOS.get(dados.get("plano"))
    renova = dados.get("renova") if dados.get("renova") in _PLANOS else None
    if situacao == "TESTE":
        try:
            dias = (date.fromisoformat(dados["vence_em"]) - (hoje or date.today())).days
        except (KeyError, TypeError, ValueError):
            dias = None
        if dias is None:
            titulo = "Você está no período grátis"
        elif dias <= 0:
            titulo = "Hoje é o último dia grátis"
        else:
            titulo = f"{'Falta' if dias == 1 else 'Faltam'} {dias} dia{'' if dias == 1 else 's'} grátis"
        return "Período grátis", "info", titulo, (
            f"Você já escolheu o {_PLANOS[renova].lower()}. O Vertex é grátis até {vence}, "
            "e o pagamento pode ser feito antes sem perder dias."
            if renova else
            f"O Vertex completo é seu até {vence}. Assine quando quiser: "
            "os dias que faltam continuam valendo."
        )
    if situacao == "ATIVA":
        if not renova:
            return "Cancelada", "alerta", plano or "Assinatura cancelada", (
                f"Você usa tudo normalmente até {vence}, sem nova cobrança. "
                "Mudou de ideia? Escolha um plano: os dias pagos continuam valendo."
            )
        detalhe = f"Pago até {vence}. Obrigado por usar o Vertex!"
        if renova != dados.get("plano"):
            detalhe = f"Pago até {vence}. Depois disso, passa para o {_PLANOS[renova].lower()}."
        return "Em dia", "sucesso", plano or "Assinatura ativa", detalhe
    if situacao == "ATRASADA":
        return "Vencida", "alerta", plano or "Seu período grátis terminou", dados.get("aviso") or ""
    if situacao == "LIMITADA":
        return "Vendas bloqueadas", "erro", "Assine para voltar a vender", (
            f"{'A mensalidade venceu' if plano else 'O período grátis terminou'} em {vence}. Seus dados estão "
            "guardados, e consultas, recebimentos e relatórios continuam liberados."
        )
    if situacao == "ISENTA":
        return "Acesso vitalício", "sucesso", "Tudo liberado, para sempre", "Esta loja não tem mensalidade."
    return "Sem cobrança", "neutro", "Esta loja não tem mensalidade", ""


def _texto(texto, tamanho, cor, peso=400):
    lbl = QLabel(texto)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(
        f"background:transparent; border:none; color:{cor};"
        f" font-size:{tamanho}px; font-weight:{peso};"
    )
    return lbl


class CartaoPlano(QFrame):
    """Um plano da vitrine: preco grande, o que inclui e o botao."""

    def __init__(self, plano, destaque=False, parent=None):
        super().__init__(parent)
        self.plano = plano
        self.setObjectName("cartaoPlano")
        self.definir_destaque(destaque)
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 24, 24, 24)
        col.setSpacing(8)

        topo = QHBoxLayout()
        topo.addWidget(_texto(plano.capitalize(), tokens.TAMANHO_LG, tokens.TEXTO, 700))
        topo.addStretch()
        self.selo = Badge("", "sucesso")
        self.selo.hide()
        topo.addWidget(self.selo)
        col.addLayout(topo)

        preco = QHBoxLayout()
        preco.setSpacing(6)
        self.lbl_preco = _texto("—", tokens.TAMANHO_TITULO, tokens.TEXTO, 700)
        self.lbl_preco.setWordWrap(False)
        preco.addWidget(self.lbl_preco)
        periodo = _texto(f"por {_PERIODO[plano]}", tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO)
        periodo.setWordWrap(False)
        preco.addWidget(periodo, alignment=Qt.AlignBottom)
        preco.addStretch()
        col.addLayout(preco)
        self.lbl_equivale = _texto("", tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO)
        col.addWidget(self.lbl_equivale)
        col.addSpacing(8)

        for item in _INCLUI:
            linha = QHBoxLayout()
            linha.setSpacing(8)
            marca = QLabel()
            marca.setStyleSheet("background:transparent; border:none;")
            marca.setPixmap(icone_pixmap("check", cor=tokens.SUCESSO, tamanho=16))
            linha.addWidget(marca)
            linha.addWidget(_texto(item, tokens.TAMANHO_BASE, tokens.TEXTO), 1)
            col.addLayout(linha)
        col.addStretch()
        col.addSpacing(12)

        self.botao = (BotaoPrimario if destaque else BotaoSecundario)(f"Assinar {plano.lower()}")
        self.botao.setMinimumHeight(46)
        self.botao.setEnabled(False)
        col.addWidget(self.botao)

    def definir_destaque(self, ligado):
        cor = tokens.PRIMARIA if ligado else tokens.BORDA_FORTE
        self.setStyleSheet(
            f"#cartaoPlano {{ background:{tokens.CARD}; border:{2 if ligado else 1}px solid {cor};"
            f" border-radius:{tokens.RADIUS_LG}px; }}"
        )

    def definir_selo(self, texto):
        self.selo.setText(texto)
        self.selo.setVisible(bool(texto))


class DialogoAssinar(DialogoPadrao):
    """Dados de quem paga. So' fecha quando a fatura foi criada."""

    def __init__(self, plano, preco, loja=None, parent=None):
        super().__init__(
            f"Assinar o {_PLANOS[plano].lower()}",
            f"{formatar_moeda(preco)} por {_PERIODO[plano]}",
            "credit-card", largura=DialogoPadrao.PEQUENO, parent=parent,
        )
        self.plano = plano
        self.url = None
        loja = loja or {}

        self.txt_nome = CampoTexto("Nome da loja ou do responsável")
        self.txt_documento = CampoTexto("Só números")
        self.txt_email = CampoTexto("voce@exemplo.com")
        self.txt_nome.setText(loja.get("nome_loja") or "")
        self.txt_documento.setText(loja.get("cnpj_cpf") or "")
        self.corpo.addWidget(campo_rotulado("Nome", self.txt_nome))
        self.corpo.addWidget(campo_rotulado("CPF ou CNPJ", self.txt_documento))
        self.corpo.addWidget(campo_rotulado(
            "E-mail", self.txt_email, "O aviso de vencimento aparece aqui no Vertex.",
        ))
        self.lbl_erro = _texto("", tokens.TAMANHO_SM, tokens.ERRO, 600)
        self.lbl_erro.hide()
        self.corpo.addWidget(self.lbl_erro)
        self.corpo.addWidget(_texto(
            "Na próxima página você escolhe Pix, boleto ou cartão.",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        ))
        self.corpo.addStretch()

        self.bt_continuar = BotaoPrimario("Ir para o pagamento")
        self.bt_continuar.setAutoDefault(False)
        self.bt_continuar.clicked.connect(self._continuar)
        for campo in (self.txt_nome, self.txt_documento, self.txt_email):
            campo.returnPressed.connect(self.bt_continuar.click)
        self.definir_botoes(self.bt_continuar)
        self.ajustar_altura()

    def _erro(self, texto):
        self.lbl_erro.setText(texto)
        self.lbl_erro.show()

    def _continuar(self):
        nome, documento, email = (
            c.text().strip() for c in (self.txt_nome, self.txt_documento, self.txt_email)
        )
        if not (nome and documento and email):
            self._erro("Preencha o nome, o CPF ou CNPJ e o e-mail.")
            return
        self.lbl_erro.hide()
        self.bt_continuar.setEnabled(False)
        self.bt_continuar.setText("Abrindo...")
        rodar_em_thread(
            self, licenca_service.assinar, self.plano, nome, documento, email,
            ao_sucesso=self._ao_criar,
            ao_erro=self._ao_erro,
            ao_finalizar=self._ao_fim,
        )

    def _ao_erro(self, erro):
        self._erro(mensagem_de_erro(erro))

    def _ao_criar(self, url):
        self.url = url
        self.accept()

    def _ao_fim(self):
        self.bt_continuar.setEnabled(True)
        self.bt_continuar.setText("Ir para o pagamento")


class PaginaAssinatura(QWidget):
    """Mensalidade do Vertex: situacao e vitrine de planos. O pagamento em
    si e' na pagina do Asaas, aberta no navegador."""

    situacao_mudou = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._precos = {}
        self._loja = {}
        self._situacao = {}
        self._consultas = 0
        self._consultando = False
        self._antes_de_pagar = (None, None)
        self._timer_pagamento = QTimer(self)
        self._timer_pagamento.setInterval(_ESPERA_PAGAMENTO_MS)
        self._timer_pagamento.timeout.connect(self._conferir_pagamento)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        situacao = Card()
        linha = QHBoxLayout(situacao)
        linha.setContentsMargins(24, 20, 24, 20)
        linha.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(6)
        self.selo = Badge("Carregando", "neutro")
        col.addWidget(self.selo, alignment=Qt.AlignLeft)
        self.lbl_situacao = _texto("", tokens.TAMANHO_XL, tokens.TEXTO, 700)
        self.lbl_detalhe = _texto("", tokens.TAMANHO_BASE, tokens.TEXTO_SECUNDARIO)
        col.addWidget(self.lbl_situacao)
        col.addWidget(self.lbl_detalhe)
        linha.addLayout(col, 1)
        self.bt_verificar = BotaoSecundario("Já paguei")
        self.bt_verificar.setToolTip("Confere agora se o pagamento já caiu")
        self.bt_verificar.clicked.connect(self._verificar)
        linha.addWidget(self.bt_verificar, alignment=Qt.AlignVCenter)
        raiz.addWidget(situacao)

        self.lbl_planos = _texto("Escolha seu plano", tokens.TAMANHO_XL, tokens.TEXTO, 600)
        raiz.addWidget(self.lbl_planos)
        planos = QHBoxLayout()
        planos.setSpacing(16)
        self._trocando = False
        self.cartoes = {
            "MENSAL": CartaoPlano("MENSAL"), "ANUAL": CartaoPlano("ANUAL", destaque=True),
        }
        for plano, cartao in self.cartoes.items():
            cartao.botao.clicked.connect(lambda _=False, p=plano: self._escolher(p))
            planos.addWidget(cartao, 1)
        raiz.addLayout(planos)
        self.lbl_rodape = _texto(
            "Pagamento por Pix, boleto ou cartão, na página segura do Asaas.",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        )
        self.lbl_rodape.setAlignment(Qt.AlignCenter)
        raiz.addWidget(self.lbl_rodape)
        self.bt_cancelar = BotaoSecundario("Cancelar assinatura")
        self.bt_cancelar.clicked.connect(self._cancelar)
        self.bt_cancelar.hide()
        raiz.addWidget(self.bt_cancelar, alignment=Qt.AlignCenter)
        # quem da' suporte pede este codigo pra achar a loja no servidor
        self.lbl_codigo = _texto("", tokens.TAMANHO_XS, tokens.TEXTO_TERCIARIO)
        self.lbl_codigo.setAlignment(Qt.AlignCenter)
        self.lbl_codigo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.bt_copiar = BotaoSecundario("Copiar código da loja", icone_nome="copy")
        self.bt_copiar.clicked.connect(self._copiar_codigo)
        self.bt_copiar.hide()
        raiz.addWidget(self.lbl_codigo)
        raiz.addWidget(self.bt_copiar, alignment=Qt.AlignCenter)
        raiz.addStretch()

    def carregar(self):
        rodar_em_thread(
            self, licenca_service.consultar,
            ao_sucesso=self._ao_situacao, ao_erro=self._ao_erro_situacao,
        )
        rodar_em_thread(
            self, licenca_service.planos,
            ao_sucesso=self._ao_planos, ao_erro=self._ao_erro_planos,
        )
        # so' pra ja' vir preenchido: falhou, o cliente digita
        rodar_em_thread(
            self, configuracoes, ao_sucesso=self._ao_loja, ao_erro=self._ao_erro_loja,
        )

    def _ao_loja(self, dados):
        self._loja = dados or {}

    def _ao_erro_loja(self, _erro):
        pass

    def _ao_erro_situacao(self, erro):
        self.selo.setText("Indisponível")
        self.selo.definir_variante("neutro")
        self.lbl_situacao.setText("Não deu para ver sua assinatura")
        self.lbl_detalhe.setText(mensagem_de_erro(erro))

    def _ao_situacao(self, dados):
        self._situacao = dados
        selo, variante, titulo, detalhe = resumo_situacao(dados)
        self.selo.setText(selo)
        self.selo.definir_variante(variante)
        self.lbl_situacao.setText(titulo)
        self.lbl_detalhe.setText(detalhe)
        codigo = dados.get("codigo")
        self.lbl_codigo.setText(f"Código desta loja: {codigo}" if codigo else "")
        self.bt_copiar.setVisible(bool(codigo))
        isenta = dados.get("situacao") == "ISENTA"
        for peca in (self.lbl_planos, self.lbl_rodape, self.bt_verificar, *self.cartoes.values()):
            peca.setVisible(not isenta)
        self._atualizar_cartoes()
        self.situacao_mudou.emit(dados)

    def _copiar_codigo(self):
        QGuiApplication.clipboard().setText(self._situacao.get("codigo") or "")
        informar(self, "Assinatura", "Código copiado.")

    def _ao_planos(self, precos):
        self._precos = {"MENSAL": precos["mensal"], "ANUAL": precos["anual"]}
        for plano, cartao in self.cartoes.items():
            cartao.lbl_preco.setText(formatar_moeda(self._precos[plano]))
        self.cartoes["MENSAL"].lbl_equivale.setText("Cobrado todo mês")
        self.cartoes["ANUAL"].lbl_equivale.setText(
            f"Equivale a {formatar_moeda(precos['anual'] / 12)} por mês"
        )
        self._atualizar_cartoes()

    def _ao_erro_planos(self, erro):
        self._precos = {}
        self._atualizar_cartoes()
        informar(self, "Planos", mensagem_de_erro(erro))

    def _atualizar_cartoes(self):
        """`plano` e' o que esta' pago; `renova`, o da proxima cobranca
        (None = ainda nao assinou, ou cancelou)."""
        atual, renova = self._situacao.get("plano"), self._situacao.get("renova")
        assinante = renova in self.cartoes
        self.lbl_planos.setText("Seu plano" if assinante else "Escolha seu plano")
        for plano, cartao in self.cartoes.items():
            cartao.definir_destaque(plano == (renova if assinante else "ANUAL"))
            economia = (
                texto_economia(self._precos["MENSAL"], self._precos["ANUAL"])
                if plano == "ANUAL" and self._precos else ""
            )
            if assinante and plano == renova:
                cartao.definir_selo("Próximo plano" if atual in self.cartoes and atual != renova else "Seu plano")
                cartao.botao.setText("Abrir fatura")
            else:
                cartao.definir_selo(economia)
                cartao.botao.setText(f"{'Trocar para o' if assinante else 'Assinar'} {plano.lower()}")
            cartao.botao.setEnabled(bool(self._precos) and not self._trocando)
        self.bt_cancelar.setVisible(assinante)
        self.bt_cancelar.setEnabled(not self._trocando)

    def _escolher(self, plano):
        renova = self._situacao.get("renova")
        if renova in self.cartoes and renova != plano:
            self._trocar(plano)
        else:
            self._assinar(plano)

    def _trocar(self, plano):
        vence = _data(self._situacao.get("vence_em"))
        preco = f"{formatar_moeda(self._precos[plano])} por {_PERIODO[plano]}"
        if perguntar(
            self, "Trocar de plano",
            f"Trocar para o {_PLANOS[plano].lower()}, {preco}?\n\n"
            f"Nada é cobrado agora. O que você já tem vale até {vence}, "
            "e o plano novo começa depois disso.",
            sim="Trocar de plano", nao="Voltar",
        ) == QMessageBox.Yes:
            self._mudar("Plano trocado.", licenca_service.trocar, plano)

    def _cancelar(self):
        vence = _data(self._situacao.get("vence_em"))
        if perguntar(
            self, "Cancelar assinatura",
            f"Cancelar a assinatura do Vertex?\n\n"
            f"Você usa tudo normalmente até {vence} e não é mais cobrado. "
            "Depois disso, novas vendas ficam bloqueadas, mas seus dados "
            "continuam guardados e você pode assinar de novo quando quiser.",
            sim="Cancelar assinatura", nao="Manter assinatura", padrao_sim=False,
        ) == QMessageBox.Yes:
            self._mudar("Assinatura cancelada. Você não será mais cobrado.", licenca_service.cancelar)

    def _mudar(self, sucesso, funcao, *args):
        self._trocando = True
        self._aviso_mudanca = sucesso
        self._timer_pagamento.stop()  # a fatura que estava aberta deixou de valer
        self._atualizar_cartoes()
        rodar_em_thread(
            self, funcao, *args,
            ao_sucesso=self._ao_mudar, ao_erro=self._ao_erro_verificar, ao_finalizar=self._ao_mudar_fim,
        )

    def _ao_mudar(self, dados):
        self._ao_situacao(dados)
        informar(self, "Assinatura", self._aviso_mudanca)

    def _ao_mudar_fim(self):
        self._trocando = False
        self._atualizar_cartoes()

    def _verificar(self):
        self.bt_verificar.setEnabled(False)
        rodar_em_thread(
            self, licenca_service.verificar,
            ao_sucesso=self._ao_verificar,
            ao_erro=self._ao_erro_verificar,
            ao_finalizar=self._ao_verificar_fim,
        )

    def _ao_erro_verificar(self, erro):
        informar(self, "Assinatura", mensagem_de_erro(erro))

    def _ao_verificar_fim(self):
        self.bt_verificar.setEnabled(True)

    def _ao_verificar(self, dados):
        # pagamento novo: quem avisa e' a janela principal (_avisar_pagamento)
        pagou = self._pagou(dados, (self._situacao.get("plano"), self._situacao.get("vence_em")))
        if pagou:
            self._timer_pagamento.stop()
        self._ao_situacao(dados)
        if not pagou:
            informar(self, "Assinatura", "Acesso vitalício liberado." if dados.get("situacao") == "ISENTA"
                     else "Sua assinatura está em dia." if dados.get("situacao") == "ATIVA"
                     else "O pagamento ainda não apareceu. Boleto demora mais que Pix para cair.")

    @staticmethod
    def _pagou(dados, antes):
        return dados.get("situacao") == "ATIVA" and (dados.get("plano"), dados.get("vence_em")) != antes

    def _assinar(self, plano):
        dialogo = DialogoAssinar(plano, self._precos[plano], self._loja, self)
        if dialogo.exec() != QDialog.Accepted:
            return
        QDesktopServices.openUrl(QUrl(dialogo.url))
        self.lbl_detalhe.setText(
            "A fatura abriu no navegador. Assim que o pagamento cair, o Vertex "
            "libera sozinho. Boleto costuma levar 1 dia útil."
        )
        self._antes_de_pagar = (self._situacao.get("plano"), self._situacao.get("vence_em"))
        self._consultas = 0
        self._timer_pagamento.start()

    def _conferir_pagamento(self):
        if self._consultando:
            return
        self._consultas += 1
        if self._consultas >= _CONSULTAS_PAGAMENTO:
            self._timer_pagamento.stop()
        self._consultando = True
        rodar_em_thread(
            self, licenca_service.verificar,
            ao_sucesso=self._ao_conferir_pagamento,
            ao_erro=self._ao_erro_conferir,
            ao_finalizar=self._ao_conferir_fim,
        )

    def _ao_conferir_pagamento(self, dados):
        if not self._pagou(dados, self._antes_de_pagar):
            # ja' assinou, falta pagar: mostra o plano sem apagar a orientacao
            self._situacao = {**self._situacao, "renova": dados.get("renova")}
            self._atualizar_cartoes()
            return
        self._timer_pagamento.stop()
        QApplication.alert(self.window())  # pisca na barra: a pessoa esta' no navegador
        self._ao_situacao(dados)

    def _ao_erro_conferir(self, _erro):
        pass  # sem internet por um instante: tenta de novo na proxima

    def _ao_conferir_fim(self):
        self._consultando = False


class TelaAssinatura(QScrollArea):
    """A pagina de planos como tela propria, no centro da janela."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea { background:transparent; border:none; }")
        fundo = QWidget()
        fundo.setStyleSheet("background:transparent;")
        linha = QHBoxLayout(fundo)
        linha.setContentsMargins(24, 32, 24, 32)
        self.pagina = PaginaAssinatura()
        self.pagina.setMaximumWidth(960)
        linha.addStretch(1)
        linha.addWidget(self.pagina, 20)
        linha.addStretch(1)
        self.setWidget(fundo)

    def carregar(self):
        self.pagina.carregar()


class DialogoPagamentoEfetuado(DialogoPadrao):
    """Fica na tela ate' a pessoa fechar, e vem pra frente do navegador."""

    def __init__(self, dados, parent=None):
        super().__init__(
            "Pagamento efetuado", "Seu Vertex está liberado", "check",
            cor=tokens.SUCESSO, cor_fundo=tokens.SUCESSO_CLARO,
            largura=DialogoPadrao.PEQUENO, parent=parent,
        )
        plano = _PLANOS.get(dados.get("plano"), "Assinatura")
        self.corpo.addWidget(_texto("Obrigado! Recebemos seu pagamento.", tokens.TAMANHO_XL, tokens.TEXTO, 700))
        self.corpo.addWidget(_texto(
            f"{plano} pago até {_data(dados.get('vence_em'))}. Já pode vender normalmente.",
            tokens.TAMANHO_MD, tokens.TEXTO_SECUNDARIO,
        ))
        self.corpo.addStretch()
        self.bt_ok = BotaoPrimario("Continuar")
        self.bt_ok.clicked.connect(self.accept)
        self.definir_botoes(self.bt_ok)
        self.bt_cancelar.hide()
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.ajustar_altura()


class DialogoBloqueio(DialogoPadrao):
    """Venda recusada porque o prazo acabou (402)."""

    def __init__(self, admin, no_carrinho=False, parent=None):
        super().__init__(
            "Escolha um plano para continuar vendendo", "Seu prazo no Vertex terminou", "credit-card",
            largura=DialogoPadrao.PEQUENO, parent=parent,
        )
        linhas = ["Seus produtos, clientes e histórico estão guardados."]
        if no_carrinho:
            linhas.append("Esta venda continua no carrinho. É só finalizar depois.")
        linhas.append(
            "Pague por Pix, boleto ou cartão. Quando o pagamento cair, as vendas voltam sozinhas."
            if admin else "Peça ao administrador da loja para escolher o plano."
        )
        for texto in linhas:
            linha = QHBoxLayout()
            linha.setSpacing(12)
            marca = QLabel()
            marca.setStyleSheet("background:transparent;")
            marca.setPixmap(icone_pixmap("check", cor=tokens.SUCESSO, tamanho=18))
            linha.addWidget(marca, alignment=Qt.AlignTop)
            linha.addWidget(_texto(texto, tokens.TAMANHO_MD, tokens.TEXTO), 1)
            self.corpo.addLayout(linha)
        self.corpo.addStretch()
        self.bt_planos = BotaoPrimario("Ver planos" if admin else "Entendi")
        self.bt_planos.clicked.connect(self.accept)
        self.definir_botoes(self.bt_planos, "Agora não")
        self.bt_cancelar.setVisible(admin)
        self.ajustar_altura()


def avisar_bloqueio(widget, no_carrinho=False):
    """Explica o bloqueio; "Ver planos" leva pra tela Assinatura. Devolve
    True quando a pessoa foi ver os planos."""
    admin = usuario_e_admin()
    janela = widget.window()
    if DialogoBloqueio(admin, no_carrinho, janela).exec() != QDialog.Accepted or not admin:
        return False
    # um dialogo (ex.: lancar fiado) tem a janela principal como ancestral
    while janela is not None and not hasattr(janela, "_abrir_assinatura"):
        janela = janela.parentWidget()
    if janela is None:
        return False
    janela._abrir_assinatura()
    return True
