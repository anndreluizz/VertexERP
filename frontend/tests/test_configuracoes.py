"""Testes da tela de Configurações -- por enquanto só a aba
"Hardware / Scanner" (informativa: leitor USB/Bluetooth já funciona
sem nenhuma configuração, ver telas/pdv/ e telas/cadastro_produto.py)."""
from unittest import mock

import pytest

from telas.configuracoes import Configuracoes


_telas_criadas = []


@pytest.fixture(autouse=True)
def _descarta_telas():
    """Cada Configuracoes agora carrega varias paginas pesadas: destrui na
    hora (e nao so' quando outro teste esvazia a fila), senao o
    esvaziamento tardio em test_toast.py aborta o Qt."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent

    while _telas_criadas:
        _telas_criadas.pop().deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _tela_configuracoes():
    with mock.patch("telas.configuracoes.configuracoes.configuracoes", return_value={}):
        with mock.patch("telas.configuracoes.paginas.me", return_value={"nome": "Usuário Teste", "id": 1}):
            with mock.patch("services.preferencias_service.carregar", return_value={}):
                with mock.patch(
                    "services.impressora_termica_service.listar_impressoras_windows",
                    return_value=[],
                ):
                    with mock.patch(
                        "services.preferencias_service.carregar_impressora_termica",
                        return_value=None,
                    ):
                        tela = Configuracoes()
                        _telas_criadas.append(tela)
                        return tela


def test_botao_hardware_scanner_esta_habilitado():
    tela = _tela_configuracoes()
    assert tela.bt_hardware.isEnabled()


def test_clicar_em_hardware_abre_a_aba_certa():
    tela = _tela_configuracoes()
    tela._selecionar_aba(6)

    assert tela.paginas.currentIndex() == 6
    assert tela.bt_hardware.isChecked()


    # usuarios, perfis e auditoria: paginas da propria tela (sem janela) e
    # so' vao ao servidor quando abertas
    with mock.patch("telas.gerenciar_usuarios.PaginaUsuarios.carregar") as usuarios, \
         mock.patch("telas.gerenciar_perfis.PaginaPerfis.carregar") as perfis, \
         mock.patch("telas.log_auditoria.PaginaAuditoria.carregar") as auditoria:
        assert not (usuarios.called or perfis.called or auditoria.called)

        tela.bt_usuarios_menu.click()
        assert tela.paginas.currentIndex() == 9
        assert tela.bt_usuarios_menu.isChecked()
        assert not tela.barra_salvar.isVisible()
        usuarios.assert_called_once()

        tela.pagina_usuarios.abrir_perfis.emit()
        assert tela.paginas.currentIndex() == 10
        assert tela.bt_perfis_menu.isChecked()
        perfis.assert_called_once()

        tela.pagina_usuarios.abrir_auditoria.emit()
        assert tela.paginas.currentIndex() == 11
        auditoria.assert_called_once()


def test_lojas_desativada_some_do_combo_do_terminal_e_tem_botoes():
    tela = _tela_configuracoes()
    lojas = [
        {"id": 1, "nome": "Matriz", "ativa": True},
        {"id": 2, "nome": "Filial", "ativa": False},
    ]

    with mock.patch("services.preferencias_service.carregar_loja_id", return_value=None):
        tela._ao_carregar_lojas_sucesso(lojas)

    itens = [tela.combo_loja_terminal.itemText(i) for i in range(tela.combo_loja_terminal.count())]
    assert itens == ["(usar a loja do usuário)", "Matriz"]
    assert tela.lista_lojas.count() == 2

    with mock.patch("services.preferencias_service.carregar_loja_id", return_value=2):
        tela._ao_carregar_lojas_sucesso(lojas)

    assert tela.combo_loja_terminal.currentText() == "Filial (desativada)"


def test_listar_lojas_esconde_inativas_por_padrao():
    from services import loja_service

    resposta = mock.Mock(status_code=200)
    resposta.json.return_value = [{"id": 1, "ativa": True}, {"id": 2, "ativa": False}]
    with mock.patch("services.loja_service.get", return_value=resposta):
        assert [l["id"] for l in loja_service.listar_lojas()] == [1]
        assert len(loja_service.listar_lojas(True)) == 2


def test_busca_do_menu_de_configuracoes():
    from telas.configuracoes.configuracoes import secao_corresponde
    assert secao_corresponde("cupom", "Impressora e cupom")
    assert secao_corresponde("CHAVE", "Pagamentos e PIX")
    assert secao_corresponde("senha", "Usuários")
    assert secao_corresponde("usuario", "Usuários")
    assert secao_corresponde("cargo", "Perfis de acesso")
    assert not secao_corresponde("pix", "Backup")
    assert secao_corresponde("", "Backup")


# ---- exigir 2FA dos administradores --------------------------------


def test_exigir_2fa_admin_comeca_desligado_e_carrega_do_servidor():
    tela = _tela_configuracoes()
    assert tela.exigir_2fa_admin.isChecked() is False

    tela._ao_carregar_sucesso({"exigir_2fa_admin": True})
    assert tela.exigir_2fa_admin.isChecked() is True

    tela._ao_carregar_sucesso({"exigir_2fa_admin": False})
    assert tela.exigir_2fa_admin.isChecked() is False


def test_salvar_envia_exigir_2fa_admin_ao_servidor():
    tela = _tela_configuracoes()
    tela._ao_carregar_sucesso({})
    tela.exigir_2fa_admin.setChecked(True)

    with mock.patch("telas.configuracoes.configuracoes.rodar_em_thread"):
        tela.salvar()

    assert tela._salvar_dados_pendente["exigir_2fa_admin"] is True


def test_mascarar_dados_clientes_carrega_e_salva():
    tela = _tela_configuracoes()
    assert tela.mascarar_dados_clientes.isChecked() is False

    tela._ao_carregar_sucesso({"mascarar_dados_clientes": True})
    assert tela.mascarar_dados_clientes.isChecked() is True

    with mock.patch("telas.configuracoes.configuracoes.rodar_em_thread"):
        tela.salvar()
    assert tela._salvar_dados_pendente["mascarar_dados_clientes"] is True


def test_pagina_de_auditoria_filtra_por_texto_e_mostra_nome_em_portugues():
    from datetime import datetime
    from telas.log_auditoria import PaginaAuditoria

    pagina = PaginaAuditoria()
    agora = datetime.now().isoformat()
    pagina._nomes_acao = {"produtos.excluir": "Excluir produtos"}
    pagina._logs = [
        {"data": agora, "usuario_nome": "Ana", "acao": "produtos.excluir", "ip": "1.1.1.1", "detalhes": ""},
        {"data": agora, "usuario_nome": "Bia", "acao": "vendas.cancelar", "ip": "", "detalhes": "venda 9"},
    ]
    pagina._escolher_periodo("tudo")
    assert pagina.tabela.rowCount() == 2
    assert pagina.tabela.item(0, 2).text() == "Excluir produtos"

    pagina.busca.setText("bia")
    assert pagina.tabela.rowCount() == 1
