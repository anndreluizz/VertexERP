from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
)

from widgets.dialogs.message_dialog import perguntar
from design import tokens
from design.icons import icone_pixmap
from design.responsive import tamanho_fixo_seguro
from design.widgets import BotaoPrimario, BotaoSecundario, CampoTexto
from services import api, servidor_local
from services.preferencias_service import salvar_servidor, carregar_servidor
from services.worker import rodar_em_thread


class ConectarServidorDialog(QDialog):
    """Configura o endereço do PC-servidor pra uma instalação Terminal
    (só o frontend, sem backend/banco locais). Permite salvar mesmo se
    o teste de conexão falhar — o servidor pode simplesmente ainda não
    estar ligado no momento em que o terminal está sendo configurado."""

    def __init__(self, parent=None):

        super().__init__(parent)

        self.confirmado = False

        self.setWindowTitle("Conectar ao servidor")
        tamanho_fixo_seguro(self, 420, 480 if servidor_local.raiz_servidor() else 430)
        self.setStyleSheet(f"background:{tokens.CARD};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 24)
        layout.setSpacing(8)

        icone = QLabel()
        icone.setFixedSize(56, 56)
        icone.setAlignment(Qt.AlignCenter)
        icone.setStyleSheet(f"""
            background:{tokens.PRIMARIA_CLARA}; border-radius:28px;
        """)
        icone.setPixmap(icone_pixmap("store", cor=tokens.PRIMARIA, tamanho=24))

        layout.addWidget(icone, alignment=Qt.AlignHCenter)
        layout.addSpacing(6)

        titulo = QLabel("Conectar ao servidor")
        titulo.setAlignment(Qt.AlignCenter)
        titulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_LG}px;
            font-weight:600; color:{tokens.TEXTO};
        """)

        subtitulo = QLabel(
            "Este computador é um caixa (terminal) — informe o endereço "
            "do PC que funciona como servidor da loja."
        )
        subtitulo.setWordWrap(True)
        subtitulo.setAlignment(Qt.AlignCenter)
        subtitulo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px;
            color:{tokens.TEXTO_SECUNDARIO};
        """)

        layout.addWidget(titulo)
        layout.addWidget(subtitulo)
        layout.addSpacing(12)

        lbl_campo = QLabel("Endereço do servidor")
        lbl_campo.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_XS}px;
            font-weight:600; color:{tokens.TEXTO_TERCIARIO};
        """)

        self.endereco = CampoTexto("Ex.: 192.168.0.10")
        self.endereco.setText(carregar_servidor() or "")
        self.endereco.setMinimumHeight(44)

        layout.addWidget(lbl_campo)
        layout.addWidget(self.endereco)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setMinimumHeight(50)
        self.lbl_status.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px;
            color:{tokens.TEXTO_TERCIARIO};
        """)
        layout.addWidget(self.lbl_status)

        layout.addStretch()

        linha_botoes = QHBoxLayout()
        linha_botoes.setSpacing(8)

        self.bt_testar = BotaoSecundario("Testar conexão")
        self.bt_testar.setMinimumHeight(44)
        self.bt_testar.clicked.connect(self.testar)

        bt_salvar = BotaoPrimario("Salvar")
        bt_salvar.setMinimumHeight(44)
        bt_salvar.clicked.connect(self.salvar)

        linha_botoes.addWidget(self.bt_testar)
        linha_botoes.addWidget(bt_salvar)

        layout.addLayout(linha_botoes)

        # endereço salvo por engano no PC que tem o banco: sem isso, só
        # sabendo digitar 127.0.0.1 pra voltar
        if servidor_local.raiz_servidor():
            bt_este_pc = BotaoSecundario("Este computador é o servidor")
            bt_este_pc.setMinimumHeight(40)
            bt_este_pc.clicked.connect(self.usar_este_pc)
            layout.addWidget(bt_este_pc)

        bt_fechar = BotaoSecundario("Fechar")
        bt_fechar.setMinimumHeight(40)
        bt_fechar.clicked.connect(self.reject)

        layout.addWidget(bt_fechar)

    def testar(self):

        endereco = self.endereco.text().strip()

        if not endereco:
            self._status("Informe um endereço.", tokens.ALERTA)
            return

        self.bt_testar.setEnabled(False)
        self._status("Testando conexão...", tokens.TEXTO_TERCIARIO)

        rodar_em_thread(
            self,
            api.testar_conexao,
            endereco,
            ao_sucesso=self._ao_testar_sucesso,
            ao_erro=self._ao_testar_erro,
            ao_finalizar=self._ao_testar_finalizado,
        )

    def _ao_testar_sucesso(self, resposta):
        if resposta.status_code == 200:
            self._status(f"Conectado com sucesso em {api.URL}!", tokens.SECUNDARIA)
        else:
            self._status(
                "Não foi possível conectar agora — confira se o servidor "
                "está ligado e na mesma rede. Você ainda pode salvar e "
                "tentar de novo depois.",
                tokens.ALERTA,
            )

    def _ao_testar_erro(self, erro):
        if isinstance(erro, api.CertificadoServidorMudou):
            self._perguntar_confiar_de_novo()
            return

        self._status(
            "Não foi possível conectar agora — confira se o servidor "
            "está ligado e na mesma rede. Você ainda pode salvar e "
            "tentar de novo depois.",
            tokens.ALERTA,
        )

    def _ao_testar_finalizado(self):
        self.bt_testar.setEnabled(True)

    def _perguntar_confiar_de_novo(self):
        """O certificado salvo pra esse servidor não bate mais com o
        que ele está apresentando agora -- normal depois de reinstalar
        o Servidor (ver services/tls_confianca.py), mas também o sinal
        de segurança que justifica não confiar automaticamente sem
        perguntar, diferente do primeiro contato."""

        resposta = perguntar(
            self,
            "Certificado do servidor mudou",
            "O certificado deste servidor é diferente do que estava "
            "salvo como confiável.\n\n"
            "Isso é esperado se o Servidor foi reinstalado ou trocou "
            "de computador recentemente. Se você não fez nenhuma "
            "mudança assim, pode ser um problema de segurança na "
            "rede.\n\n"
            "Confiar no certificado atual mesmo assim?", sim="Confiar no certificado", nao="Não confiar")

        if resposta != QMessageBox.Yes:
            self._status(
                "Conexão não confirmada — o certificado salvo "
                "anteriormente continua sendo exigido.",
                tokens.ALERTA,
            )
            return

        api.confiar_de_novo_no_servidor_atual()
        self.testar()

    def salvar(self):

        endereco = self.endereco.text().strip()

        if not endereco:
            self._status("Informe um endereço.", tokens.ALERTA)
            return

        api.definir_url(endereco)
        salvar_servidor(endereco)

        self.confirmado = True
        self.accept()

    def usar_este_pc(self):

        self.endereco.setText("127.0.0.1")
        self.salvar()

    def _status(self, texto, cor):
        self.lbl_status.setStyleSheet(f"""
            background:transparent; font-size:{tokens.TAMANHO_SM}px; color:{cor};
        """)
        self.lbl_status.setText(texto)
