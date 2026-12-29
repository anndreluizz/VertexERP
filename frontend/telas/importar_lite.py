"""Traz pro ERP a loja que comecou no Vertex Lite (app de celular): escolhe o
backup do app, confere o resumo e confirma. As regras ficam no servidor (ver
backend/app/services/importacao_lite_service.py)."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QGridLayout, QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from design import tokens
from design.widgets import BotaoPrimario, BotaoSecundario, Card, DialogoPadrao
from services.importacao_lite_service import conferir_lite, importar_lite
from services.worker import rodar_em_thread
from utils.formatacao import formatar_moeda
from widgets.dialogs.message_dialog import Mensagem


def _rotulo(texto, tamanho, cor, peso=400):
    lbl = QLabel(texto)
    lbl.setWordWrap(True)
    # nome de loja e de cliente vem do arquivo: nunca interpretar como HTML
    lbl.setTextFormat(Qt.PlainText)
    lbl.setStyleSheet(
        f"background:transparent; color:{cor}; font-size:{tamanho}px; font-weight:{peso};"
    )
    return lbl


def _plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


class ImportarLiteDialog(DialogoPadrao):

    importado = Signal()

    def __init__(self, parent=None):
        super().__init__(
            "Trazer dados do Vertex Lite",
            "Do aplicativo de celular para este sistema",
            "download", largura=DialogoPadrao.GRANDE, parent=parent,
        )
        self._conteudo = None

        self.paginas = QStackedWidget()
        self.pagina_arquivo = self._criar_pagina_arquivo()
        self.pagina_resumo = QWidget()
        self._layout_resumo = QVBoxLayout(self.pagina_resumo)
        self._layout_resumo.setContentsMargins(0, 0, 0, 0)
        self._layout_resumo.setSpacing(16)
        self.paginas.addWidget(self.pagina_arquivo)
        self.paginas.addWidget(self.pagina_resumo)
        self.corpo.addWidget(self.paginas, stretch=1)

        self.bt_escolher = BotaoPrimario("Escolher o arquivo", icone_nome="file-text")
        self.bt_escolher.clicked.connect(self._escolher)
        self.definir_botoes(self.bt_escolher)
        self.bt_confirmar = BotaoPrimario("Trazer os dados", icone_nome="check")
        self.bt_confirmar.setMinimumWidth(200)
        self.bt_confirmar.clicked.connect(self._confirmar)
        self.rodape.addWidget(self.bt_confirmar)
        self.bt_voltar = BotaoSecundario("Escolher outro arquivo")
        self.bt_voltar.clicked.connect(lambda: self._mostrar(self.pagina_arquivo))
        self.rodape.insertWidget(0, self.bt_voltar)
        self._mostrar(self.pagina_arquivo)

    def _mostrar(self, pagina):
        inicio = pagina is self.pagina_arquivo
        self.paginas.setCurrentWidget(pagina)
        self.bt_escolher.setVisible(inicio)
        self.bt_confirmar.setVisible(not inicio)
        self.bt_voltar.setVisible(not inicio)

    def _criar_pagina_arquivo(self):
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        for titulo, texto in (
            ("1. No celular, abra Mais e toque em \"Levar para o Vertex ERP\"",
             "Mande o arquivo para este computador pelo WhatsApp, e-mail ou cabo."),
            ("2. Aqui, escolha o arquivo que chegou",
             "O nome começa com vertex_lite_backup."),
            ("3. Confira o resumo e confirme",
             "Nada é gravado antes de você confirmar."),
        ):
            cartao = Card(sombra=False)
            dentro = QVBoxLayout(cartao)
            dentro.setContentsMargins(16, 16, 16, 16)
            dentro.setSpacing(4)
            dentro.addWidget(_rotulo(titulo, tokens.TAMANHO_MD, tokens.TEXTO, 700))
            dentro.addWidget(_rotulo(texto, tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO))
            layout.addWidget(cartao)
        layout.addWidget(_rotulo(
            "Vêm os produtos, os clientes, o saldo do fiado e as contas a pagar em "
            "aberto. As vendas antigas continuam no celular. O que já está "
            "cadastrado aqui não muda.",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        ))
        layout.addStretch()
        return pagina

    def _escolher(self):
        caminho, _ = QFileDialog.getOpenFileName(
            self, "Escolher o backup do Vertex Lite", "",
            "Backup do Vertex Lite (*.db);;Todos os arquivos (*)",
        )
        if not caminho:
            return
        try:
            with open(caminho, "rb") as arquivo:
                self._conteudo = arquivo.read()
        except OSError as erro:
            Mensagem.erro(self, f"Não foi possível abrir o arquivo.\n{erro}")
            return
        self.bt_escolher.setEnabled(False)
        rodar_em_thread(
            self, conferir_lite, self._conteudo,
            ao_sucesso=self._ao_conferir,
            ao_erro=self._ao_conferir_erro,
            ao_finalizar=self._ao_conferir_fim,
        )

    def _ao_conferir_erro(self, erro):
        Mensagem.erro(self, str(erro))

    def _ao_conferir_fim(self):
        self.bt_escolher.setEnabled(True)

    def _ao_conferir(self, r):
        while self._layout_resumo.count():
            item = self._layout_resumo.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        def existentes(n):
            return f"{_plural(n, 'já estava', 'já estavam')} aqui" if n else "Todos novos"

        conteudo = QWidget()
        grade = QGridLayout(conteudo)
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setSpacing(16)
        for i, (titulo, valor, apoio) in enumerate((
            ("Produtos", str(r["produtos_novos"]), existentes(r["produtos_existentes"])),
            ("Clientes", str(r["clientes_novos"]), existentes(r["clientes_existentes"])),
            ("Fiado a receber", formatar_moeda(r["fiado_total"]),
             _plural(r["fiado_clientes"], "cliente devendo", "clientes devendo")),
            ("Contas a pagar", formatar_moeda(r["contas_total"]),
             _plural(r["contas_novas"], "conta em aberto", "contas em aberto")),
        )):
            cartao = Card(sombra=False)
            dentro = QVBoxLayout(cartao)
            dentro.setContentsMargins(16, 16, 16, 16)
            dentro.setSpacing(4)
            dentro.addWidget(_rotulo(titulo, tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO))
            dentro.addWidget(_rotulo(valor, tokens.TAMANHO_XL, tokens.TEXTO, 700))
            dentro.addWidget(_rotulo(apoio, tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO))
            grade.addWidget(cartao, i // 2, i % 2)
        if r.get("loja"):
            self._layout_resumo.addWidget(
                _rotulo(r["loja"], tokens.TAMANHO_MD, tokens.TEXTO, 700))
        self._layout_resumo.addWidget(conteudo)

        if r["avisos"]:
            self._layout_resumo.addWidget(_rotulo(
                _plural(len(r["avisos"]), "ponto para conferir", "pontos para conferir"),
                tokens.TAMANHO_MD, tokens.TEXTO, 700,
            ))
            rolagem = QScrollArea()
            rolagem.setWidgetResizable(True)
            rolagem.setMinimumHeight(120)
            rolagem.setStyleSheet("QScrollArea { border:none; background:transparent; }")
            self.lbl_avisos = _rotulo(
                "\n".join(r["avisos"]), tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO)
            self.lbl_avisos.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            self.lbl_avisos.setTextInteractionFlags(Qt.TextSelectableByMouse)
            rolagem.setWidget(self.lbl_avisos)
            self._layout_resumo.addWidget(rolagem, 1)
        else:
            self._layout_resumo.addStretch()

        tem_novo = any(r[c] for c in (
            "produtos_novos", "clientes_novos", "fiado_clientes", "contas_novas"))
        self.bt_confirmar.setEnabled(tem_novo)
        self.bt_confirmar.setText("Trazer os dados" if tem_novo else "Tudo já está aqui")
        self._mostrar(self.pagina_resumo)

    def _confirmar(self):
        self.bt_confirmar.setEnabled(False)
        self.bt_voltar.setEnabled(False)
        rodar_em_thread(
            self, importar_lite, self._conteudo,
            ao_sucesso=self._ao_importar, ao_erro=self._ao_falhar,
            ao_finalizar=self._ao_importar_fim,
        )

    def _ao_importar_fim(self):
        self.bt_voltar.setEnabled(True)

    def _ao_falhar(self, erro):
        self.bt_confirmar.setEnabled(True)
        Mensagem.erro(self, f"Nada foi gravado.\n{erro}")

    def _ao_importar(self, r):
        Mensagem.sucesso(
            self,
            f"Pronto: {_plural(r['produtos_novos'], 'produto', 'produtos')}, "
            f"{_plural(r['clientes_novos'], 'cliente', 'clientes')} e "
            f"{formatar_moeda(r['fiado_total'])} de fiado. "
            "Daqui pra frente, venda só por aqui para o fiado não ficar em dois lugares.",
        )
        self.importado.emit()
        self.accept()
