"""Caixas anteriores: lista os caixas já fechados e, ao escolher um,
mostra o que foi vendido e o que foi recebido naquele turno, com o
resumo e o botão de reimprimir o fechamento (mesmo extrato impresso ao
fechar -- ver telas/fechar_caixa.py)."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QTableWidgetItem, QVBoxLayout,
)

from design import tokens
from design.widgets import BotaoPrimario, BotaoSecundario
from services import api
from services.caixa_service import historico_caixa, listar_movimentos_caixa, resumo_caixa_por_id
from services.worker import em_paralelo, rodar_em_thread
from telas.fechar_caixa import imprimir_fechamento
from utils.formatacao import formatar_moeda, linhas_resumo_caixa, nome_forma
from widgets.tables.standard_table import StandardTable
from utils.erros import mensagem_de_erro

_ROTULOS = {
    "RECEBIMENTO_FIADO": "Recebimento de fiado",
    "SUPRIMENTO": "Suprimento",
    "SANGRIA": "Sangria",
    "ESTORNO": "Estorno",
    "VENDA": "Venda",
    "PAGAMENTO": "Conta paga",
}


def _data(texto, formato="%d/%m/%Y %H:%M"):
    if not texto:
        return "—"
    return datetime.fromisoformat(str(texto)[:19]).strftime(formato)


def _detalhe_do_caixa(caixa_id):
    """Worker thread: resumo + movimentos do caixa escolhido."""
    resumo, movimentos = em_paralelo(
        (resumo_caixa_por_id, caixa_id), (listar_movimentos_caixa, caixa_id),
    )
    return caixa_id, resumo or {}, sorted(movimentos or [], key=lambda m: m.get("data", ""))


def separar_movimentos(movimentos):
    """(vendas, recebimentos e outros) -- vendas = VENDA/ESTORNO; o resto
    é o que entrou ou saiu da gaveta sem ser venda."""
    vendas = [m for m in movimentos if m.get("tipo") in ("VENDA", "ESTORNO")]
    outros = [m for m in movimentos if m.get("tipo") not in ("VENDA", "ESTORNO")]
    return vendas, outros


def _titulo(texto):
    lbl = QLabel(texto)
    lbl.setStyleSheet(
        f"background:transparent; font-size:{tokens.TAMANHO_MD}px;"
        f" font-weight:700; color:{tokens.TEXTO};"
    )
    return lbl


def _cartao_numero(titulo):
    """Cartão 'rótulo pequeno + valor grande + nota' (mesmo do Fechar caixa)."""
    cartao = QFrame()
    cartao.setObjectName("cartaoNumero")
    lay = QVBoxLayout(cartao)
    lay.setContentsMargins(16, 8, 16, 8)
    lay.setSpacing(2)
    cartao.lbl_titulo, cartao.lbl_valor, cartao.lbl_extra = QLabel(titulo.upper()), QLabel("—"), QLabel("")
    for lbl in (cartao.lbl_titulo, cartao.lbl_valor, cartao.lbl_extra):
        lay.addWidget(lbl)
    _pintar_cartao(cartao, tokens.TEXTO, tokens.CARD, tokens.BORDA)
    return cartao


def _pintar_cartao(cartao, cor, fundo, borda):
    cartao.setStyleSheet(
        f"QFrame#cartaoNumero {{ background:{fundo}; border:1.5px solid {borda};"
        f" border-radius:{tokens.RADIUS_MD}px; }}")
    base = "background:transparent; border:none;"
    cartao.lbl_titulo.setStyleSheet(
        f"{base} font-size:{tokens.TAMANHO_XS}px; font-weight:700;"
        f" color:{tokens.TEXTO_SECUNDARIO}; letter-spacing:0.5px;")
    cartao.lbl_valor.setStyleSheet(
        f"{base} font-size:{tokens.TAMANHO_XL}px; font-weight:700; color:{cor};")
    cartao.lbl_extra.setStyleSheet(
        f"{base} font-size:{tokens.TAMANHO_SM}px; font-weight:700; color:{cor};")


def diferenca_do_caixa(previsto, contado):
    """(cor, fundo, valor, nota) da diferença contado - previsto."""
    if contado is None:
        return tokens.TEXTO_SECUNDARIO, tokens.CARD, "—", "não contado"
    dif = float(contado) - float(previsto or 0)
    if abs(dif) < 0.01:
        return tokens.SECUNDARIA_HOVER, tokens.SUCESSO_CLARO, formatar_moeda(0), "Confere"
    if dif > 0:
        return tokens.PRIMARIA, tokens.PRIMARIA_CLARA, f"+ {formatar_moeda(dif)}", "Sobrou na gaveta"
    return tokens.ERRO, tokens.ERRO_CLARO, f"- {formatar_moeda(abs(dif))}", "Faltou na gaveta"


class CaixasAnterioresDialog(QDialog):

    def __init__(self, parent=None, caixa_id=None):
        super().__init__(parent)
        self.setWindowTitle("Caixas anteriores")
        self.caixa_id_inicial = caixa_id  # ja abre com esse caixa escolhido
        self.setStyleSheet(f"background:{tokens.FUNDO};")
        self.resize(1200, 720)

        self.caixas = []
        self.caixa_atual = None
        self.resumo = {}
        self.movimentos = []

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(24, 24, 24, 24)
        raiz.setSpacing(16)

        # ---- esquerda: lista de caixas
        esquerda = QVBoxLayout()
        esquerda.addWidget(_titulo("Caixas fechados"))
        self.tabela_caixas = StandardTable(["Data", "Operador", "Fechado às", "Na gaveta"])
        self.tabela_caixas.itemSelectionChanged.connect(self._ao_escolher_caixa)
        esquerda.addWidget(self.tabela_caixas, 1)
        self.tabela_caixas.setMinimumWidth(400)
        raiz.addLayout(esquerda, 5)

        # ---- direita: detalhe do caixa escolhido
        direita = QVBoxLayout()
        direita.setSpacing(8)

        topo = QHBoxLayout()
        self.lbl_caixa = _titulo("Escolha um caixa na lista")
        topo.addWidget(self.lbl_caixa)
        topo.addStretch()
        self.bt_imprimir = BotaoPrimario("Reimprimir fechamento", icone_nome="printer")
        self.bt_imprimir.setEnabled(False)
        self.bt_imprimir.clicked.connect(self.reimprimir)
        topo.addWidget(self.bt_imprimir)
        bt_fechar = BotaoSecundario("Fechar")
        bt_fechar.clicked.connect(self.reject)
        topo.addWidget(bt_fechar)
        direita.addLayout(topo)

        numeros = QHBoxLayout()
        numeros.setSpacing(16)
        self.cartao_previsto = _cartao_numero("Previsto na gaveta")
        self.cartao_contado = _cartao_numero("Contado")
        self.cartao_diferenca = _cartao_numero("Diferença")
        for cartao in (self.cartao_previsto, self.cartao_contado, self.cartao_diferenca):
            cartao.setVisible(False)
            numeros.addWidget(cartao, 1)
        direita.addLayout(numeros)

        self.lbl_resumo = QLabel()
        self.lbl_resumo.setWordWrap(True)
        self.lbl_resumo.setStyleSheet(
            f"background:{tokens.CARD}; border:1px solid {tokens.BORDA};"
            f" border-radius:{tokens.RADIUS_MD}px; padding:10px;"
            f" color:{tokens.TEXTO}; font-size:{tokens.TAMANHO_SM}px;"
        )
        self.lbl_resumo.setVisible(False)
        direita.addWidget(self.lbl_resumo)

        self.lbl_vendas = _titulo("Vendas")
        direita.addWidget(self.lbl_vendas)
        self.tabela_vendas = StandardTable(["Hora", "Venda", "Pagamento", "Valor"])
        direita.addWidget(self.tabela_vendas, 3)

        self.lbl_recebimentos = _titulo("Recebimentos, suprimentos e sangrias")
        direita.addWidget(self.lbl_recebimentos)
        self.tabela_recebimentos = StandardTable(["Hora", "Tipo", "Descrição", "Pagamento", "Valor"])
        direita.addWidget(self.tabela_recebimentos, 2)

        raiz.addLayout(direita, 7)

        rodar_em_thread(self, historico_caixa, None, 90, ao_sucesso=self._ao_carregar_caixas)

    # ------------------------------------------------------------------

    def _ao_carregar_caixas(self, caixas):
        self.caixas = [c for c in caixas if c.get("status") == "FECHADO"]
        self.tabela_caixas.setRowCount(len(self.caixas))
        for linha, caixa in enumerate(self.caixas):
            for coluna, texto in enumerate([
                _data(caixa["data_abertura"], "%d/%m/%Y"),
                caixa.get("usuario_nome") or "—",
                _data(caixa.get("data_fechamento"), "%d/%m %H:%M"),
                formatar_moeda(caixa.get("saldo_final")),
            ]):
                self.tabela_caixas.setItem(linha, coluna, QTableWidgetItem(texto))
        if not self.caixas:
            self.lbl_caixa.setText("Nenhum caixa fechado ainda")
        for linha, caixa in enumerate(self.caixas):
            if caixa["id"] == self.caixa_id_inicial:
                self.tabela_caixas.selectRow(linha)
                break

    def _ao_escolher_caixa(self):
        linha = self.tabela_caixas.currentRow()
        if linha < 0 or linha >= len(self.caixas):
            return
        self.caixa_atual = self.caixas[linha]
        self.bt_imprimir.setEnabled(False)
        self.lbl_caixa.setText(
            f"Caixa de {_data(self.caixa_atual['data_abertura'], '%d/%m/%Y')} · carregando..."
        )
        rodar_em_thread(
            self, _detalhe_do_caixa, self.caixa_atual["id"],
            ao_sucesso=self._ao_carregar_detalhe, ao_erro=self._ao_erro,
        )

    def _ao_erro(self, erro):
        QMessageBox.critical(self, "Caixas anteriores", mensagem_de_erro(erro))

    def _ao_carregar_detalhe(self, resultado):
        caixa_id, resumo, movimentos = resultado
        if not self.caixa_atual or caixa_id != self.caixa_atual["id"]:
            return  # a pessoa ja clicou em outro caixa

        self.resumo, self.movimentos = resumo, movimentos
        caixa = self.caixa_atual
        self.lbl_caixa.setText(
            f"Caixa de {_data(caixa['data_abertura'], '%d/%m/%Y')}"
            f" · {caixa.get('usuario_nome') or '—'}"
        )

        contado = caixa.get("valor_contado")
        # mesmas linhas da tela de Caixa (fiado separado por forma,
        # boleto que saiu da gaveta em caixa antigo) -- 3 por linha
        partes = [f"{rotulo} {formatar_moeda(valor)}" for rotulo, valor in linhas_resumo_caixa(resumo)]
        partes.append(f"Vendas a prazo {formatar_moeda(resumo.get('vendas_prazo'))}")
        grupos = ["  ·  ".join(partes[k:k + 3]) for k in range(0, len(partes), 3)]
        self.lbl_resumo.setText(
            f"Aberto {_data(caixa['data_abertura'])} · fechado {_data(caixa.get('data_fechamento'))}\n"
            + "\n".join(grupos) + "\n"
            f"Total geral do turno {formatar_moeda(resumo.get('total_geral'))}"
        )
        self.lbl_resumo.setVisible(True)

        previsto = resumo.get("total_previsto")
        cor, fundo, texto, nota = diferenca_do_caixa(previsto, contado)
        self.cartao_previsto.lbl_valor.setText(formatar_moeda(previsto))
        self.cartao_previsto.lbl_extra.setText("troco + entradas − sangrias")
        self.cartao_contado.lbl_valor.setText(formatar_moeda(contado) if contado is not None else "—")
        self.cartao_contado.lbl_extra.setText("informado ao fechar")
        _pintar_cartao(self.cartao_diferenca, cor, fundo, cor)
        self.cartao_diferenca.lbl_valor.setText(texto)
        self.cartao_diferenca.lbl_extra.setText(nota)
        for cartao in (self.cartao_previsto, self.cartao_contado, self.cartao_diferenca):
            cartao.setVisible(True)

        vendas, outros = separar_movimentos(movimentos)
        total_vendas = sum(float(m.get("valor") or 0) for m in vendas)
        self.lbl_vendas.setText(f"Vendas ({len(vendas)}) · {formatar_moeda(total_vendas)}")
        self._preencher(self.tabela_vendas, [
            [_data(m.get("data"), "%H:%M"), m.get("descricao") or "",
             nome_forma(m.get("forma_pagamento")) or "", formatar_moeda(m.get("valor"))]
            for m in vendas
        ])

        recebido = sum(
            float(m.get("valor") or 0) for m in outros if m.get("tipo") == "RECEBIMENTO_FIADO"
        )
        self.lbl_recebimentos.setText(
            f"Recebimentos, suprimentos e sangrias · recebido de fiado {formatar_moeda(recebido)}"
        )
        self._preencher(self.tabela_recebimentos, [
            [_data(m.get("data"), "%H:%M"), _ROTULOS.get(m.get("tipo"), m.get("tipo") or ""),
             m.get("descricao") or "", nome_forma(m.get("forma_pagamento")) or "",
             ("- " if m.get("tipo") == "SANGRIA" else "") + formatar_moeda(m.get("valor"))]
            for m in outros
        ])

        self.bt_imprimir.setEnabled(True)

    @staticmethod
    def _preencher(tabela, linhas):
        tabela.setRowCount(len(linhas))
        for i, linha in enumerate(linhas):
            for j, texto in enumerate(linha):
                item = QTableWidgetItem(texto)
                if j == len(linha) - 1:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tabela.setItem(i, j, item)

    def reimprimir(self):
        caixa = self.caixa_atual
        imprimir_fechamento(
            self, caixa, self.resumo, self.movimentos, caixa.get("valor_contado"),
            caixa.get("observacoes"), caixa.get("usuario_nome") or "—",
            caixa.get("data_fechamento"), api.configuracoes(),
        )
