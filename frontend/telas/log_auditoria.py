from datetime import datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from services.auditoria_service import listar_logs_auditoria
from services.perfil_service import listar_permissoes_disponiveis
from services.worker import rodar_em_thread
from design import tokens
from design.widgets import CampoTexto, tabela_lista

_PERIODOS = {"hoje": ("Hoje", 0), "7": ("7 dias", 7), "30": ("30 dias", 30), "tudo": ("Tudo", None)}


class PaginaAuditoria(QWidget):
    """So' leitura -- quem exerceu uma acao sensivel (qualquer coisa
    gatada por exigir_permissao/get_current_admin no backend), quando
    e de que IP. Pagina de Configuracoes (sem janela); o servidor
    entrega os 500 registros mais recentes e a busca/periodo filtram aqui."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._logs = []
        self._nomes_acao = {}
        self._periodo = "7"
        self._carregando = False

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(16)

        titulo = QLabel("Auditoria")
        titulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_XL}px; font-weight:600;
            color:{tokens.TEXTO};
        """)
        self.lbl_resumo = QLabel("Quem fez o quê, quando e de onde")
        self.lbl_resumo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_BASE}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)
        topo = QVBoxLayout()
        topo.setSpacing(2)
        topo.addWidget(titulo)
        topo.addWidget(self.lbl_resumo)
        raiz.addLayout(topo)

        barra = QHBoxLayout()
        barra.setSpacing(8)
        self.busca = CampoTexto("Buscar por pessoa, ação ou detalhe...", cor_foco=tokens.PRIMARIA)
        self.busca.textChanged.connect(self._preencher)
        barra.addWidget(self.busca, 1)

        self._chips = {}
        for chave, (rotulo, _dias) in _PERIODOS.items():
            chip = QPushButton(rotulo)
            chip.setCheckable(True)
            chip.setChecked(chave == self._periodo)
            chip.setFixedHeight(34)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(f"""
                QPushButton {{ padding:0 12px; border-radius:17px; font-weight:600;
                    font-size:{tokens.TAMANHO_SM}px; color:{tokens.TEXTO_SECUNDARIO};
                    background:{tokens.CARD}; border:1px solid {tokens.BORDA}; }}
                QPushButton:hover {{ background:{tokens.FUNDO}; }}
                QPushButton:checked {{ color:{tokens.PRIMARIA};
                    background:{tokens.PRIMARIA_CLARA}; border-color:{tokens.PRIMARIA_CLARA}; }}
            """)
            chip.clicked.connect(lambda _=False, c=chave: self._escolher_periodo(c))
            self._chips[chave] = chip
            barra.addWidget(chip)
        raiz.addLayout(barra)

        self.tabela = tabela_lista(["Quando", "Quem", "O que fez", "IP", "Detalhes"])
        cab = self.tabela.horizontalHeader()
        cab.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(2, QHeaderView.Stretch)
        cab.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(4, QHeaderView.Stretch)
        self.tabela.verticalHeader().setDefaultSectionSize(48)
        raiz.addWidget(self.tabela, 1)

    def showEvent(self, evento):
        super().showEvent(evento)
        self.carregar()

    def _escolher_periodo(self, chave):
        self._periodo = chave
        for c, chip in self._chips.items():
            chip.setChecked(c == chave)
        self._preencher()

    def carregar(self):
        if self._carregando:
            return
        self._carregando = True

        def buscar():
            return listar_permissoes_disponiveis(), listar_logs_auditoria()

        rodar_em_thread(
            self, buscar,
            ao_sucesso=self._ao_carregar_sucesso,
            ao_erro=self._ao_carregar_erro,
            ao_finalizar=self._ao_finalizar,
        )

    def _ao_finalizar(self):
        self._carregando = False

    def _ao_carregar_sucesso(self, resultado):
        self._nomes_acao, self._logs = resultado
        self._preencher()

    def _nome_da_acao(self, acao):
        # chave de permissão vira o nome em português; o resto fica como veio
        return self._nomes_acao.get(acao) or acao

    def _preencher(self, *_):
        dias = _PERIODOS[self._periodo][1]
        if dias is None:
            corte = None
        else:
            corte = datetime.combine(datetime.now().date(), datetime.min.time()) - timedelta(days=dias)
        termo = self.busca.text().strip().lower()

        linhas = []
        for log in self._logs:
            quando = datetime.fromisoformat(log["data"])
            if corte is not None and quando < corte:
                continue
            nome = log.get("usuario_nome") or "—"
            acao = self._nome_da_acao(log["acao"])
            detalhe = log.get("detalhes") or ""
            if termo and termo not in f"{nome} {acao} {log['acao']} {detalhe}".lower():
                continue
            linhas.append((quando, nome, acao, log.get("ip") or "", detalhe))

        self.tabela.setRowCount(len(linhas))
        for i, valores in enumerate(linhas):
            textos = (valores[0].strftime("%d/%m/%Y %H:%M"),) + valores[1:]
            for coluna, texto in enumerate(textos):
                item = QTableWidgetItem(texto)
                item.setToolTip(texto)
                self.tabela.setItem(i, coluna, item)

        total = len(self._logs)
        self.lbl_resumo.setText(
            f"{len(linhas)} registro(s) no período · {total} carregados do servidor"
            if total else "Nenhum registro ainda"
        )

    def _ao_carregar_erro(self, erro):
        QMessageBox.critical(
            self, "Erro", f"Não foi possível carregar a auditoria.\n{erro}"
        )


# nome antigo (era uma janela)
LogAuditoriaDialog = PaginaAuditoria
