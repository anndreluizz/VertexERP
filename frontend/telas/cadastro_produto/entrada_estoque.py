"""Bipou, no Novo produto, um codigo que ja' existe: uma janela so' mostra o
produto e deixa somar ao estoque. Enter confirma; bipar o mesmo codigo
de novo soma +1 (sem digitar nada)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from design import tokens
from design.widgets import BotaoPrimario, DialogoPadrao
from services.produto_service import obter_foto_produto
from utils.formatacao import formatar_moeda

LIMITE = 100000


class EntradaEstoqueDialog(DialogoPadrao):

    def __init__(self, produto, codigo_lido="", parent=None):

        super().__init__(
            "Produto já cadastrado", "Some as unidades ao estoque",
            "package", largura=DialogoPadrao.PEQUENO, parent=parent,
        )

        self.produto = produto
        self.quantidade = 1
        # bipar qualquer um destes de novo soma +1
        self._codigos = {c for c in (
            codigo_lido, produto.get("codigo"), produto.get("codigo_barras")
        ) if c}

        linha = QHBoxLayout()
        linha.setSpacing(14)
        foto = self._foto()
        if foto is not None:
            linha.addWidget(foto, 0, Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(self._rotulo(produto["nome"], tokens.TAMANHO_MD, tokens.TEXTO, True))
        info.addWidget(self._rotulo(
            f"Código {produto['codigo']} · {formatar_moeda(produto.get('preco') or 0)}",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO,
        ))
        info.addWidget(self._rotulo(
            f"Estoque atual: {produto.get('estoque') or 0:g}",
            tokens.TAMANHO_SM, tokens.TEXTO_SECUNDARIO, True,
        ))
        linha.addLayout(info, 1)
        self.corpo.addLayout(linha)

        self.lbl_quantidade = self._rotulo("", 26, tokens.PRIMARIA, True)
        self.corpo.addWidget(self.lbl_quantidade)

        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Digite a quantidade e Enter, ou bipe de novo (+1)")
        self.campo.setMinimumHeight(40)
        self.campo.returnPressed.connect(self._enter)
        self.corpo.addWidget(self.campo)

        self.bt_adicionar = BotaoPrimario("Adicionar", icone_nome="check")
        self.bt_adicionar.setAutoDefault(False)
        self.bt_adicionar.clicked.connect(self.accept)
        self.definir_botoes(self.bt_adicionar)
        self.bt_cancelar.setAutoDefault(False)

        self._atualizar()
        self.campo.setFocus()

    @staticmethod
    def _rotulo(texto, tamanho, cor, negrito=False):
        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"background:transparent; color:{cor}; font-size:{tamanho}px;"
            f"font-weight:{800 if negrito else 500};"
        )
        return lbl

    def _foto(self):
        if not self.produto.get("tem_foto"):
            return None
        try:
            pixmap = QPixmap()
            if not pixmap.loadFromData(obter_foto_produto(self.produto["id"]) or b""):
                return None
        except Exception:
            return None  # sem foto a janela funciona igual
        lbl = QLabel()
        lbl.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return lbl

    def _atualizar(self):
        total = (self.produto.get("estoque") or 0) + self.quantidade
        self.lbl_quantidade.setText(
            f"Adicionar: {self.quantidade}   →   estoque {total:g}"
        )

    def _enter(self):

        texto = self.campo.text().strip()
        self.campo.clear()

        if not texto:
            self.accept()  # Enter vazio confirma o que esta' na tela
        elif texto in self._codigos:
            self.quantidade = min(self.quantidade + 1, LIMITE)
            self._atualizar()
        elif texto.isdigit() and 0 < int(texto) <= LIMITE:
            self.quantidade = int(texto)
            self.accept()
        # qualquer outro texto (outro codigo, lixo) e' ignorado
