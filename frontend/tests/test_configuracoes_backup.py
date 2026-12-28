"""Testes da aba Backup em Configurações (Fase 6, Onda 10) --
visibilidade (admin-only) e a tabela de histórico populada a partir
do backend."""
from unittest import mock

from telas.configuracoes import Configuracoes


def _tela_configuracoes(admin=False):
    with mock.patch("telas.configuracoes.configuracoes.configuracoes", return_value={}), \
         mock.patch("telas.configuracoes.paginas.me", return_value={"nome": "Usuário Teste", "id": 1}), \
         mock.patch("telas.configuracoes.configuracoes.usuario_e_admin", return_value=admin), \
         mock.patch("services.preferencias_service.carregar", return_value={}), \
         mock.patch(
             "services.impressora_termica_service.listar_impressoras_windows",
             return_value=[],
         ), \
         mock.patch(
             "services.preferencias_service.carregar_impressora_termica",
             return_value=None,
         ):
        return Configuracoes()


def test_botao_backup_escondido_pra_quem_nao_e_admin():
    # isHidden() (nao isVisible()) de proposito -- reflete a flag
    # explicita do proprio widget, sem depender da cadeia de
    # visibilidade de um ancestral que aqui nunca foi mostrado (mesmo
    # motivo documentado em test_conectividade.py)
    tela = _tela_configuracoes(admin=False)
    assert tela.bt_backup.isHidden() is True


def test_botao_backup_visivel_pra_admin():
    tela = _tela_configuracoes(admin=True)
    assert tela.bt_backup.isHidden() is False


def test_selecionar_aba_backup_carrega_historico_uma_vez(esperar_threads):
    tela = _tela_configuracoes(admin=True)

    resposta = {
        "itens": [
            {"nome": "vertexerp_teste.sql", "tamanho_bytes": 2048,
             "criado_em": "2026-09-22T10:00:00"},
        ],
        "pasta": r"C:\Users\Teste\Documents\VertexERP\Backups",
    }

    with mock.patch(
        "telas.configuracoes.backup.backup_service.listar_backups",
        return_value=resposta,
    ) as listar_mock:

        tela._selecionar_aba(8)
        esperar_threads(tela)

        # reabrir a aba nao deveria bater na rede de novo (so' na
        # primeira vez, ver self._backups_carregados)
        tela._selecionar_aba(0)
        tela._selecionar_aba(8)
        esperar_threads(tela)

    listar_mock.assert_called_once()
    assert tela.tabela_backups.rowCount() == 1
    assert tela.tabela_backups.item(0, 0).text() == "vertexerp_teste.sql"
    assert tela._pasta_backups_atual == resposta["pasta"]


def _carregar_aba_backup(tela, resposta, esperar_threads):
    with mock.patch(
        "telas.configuracoes.backup.backup_service.listar_backups",
        return_value=resposta,
    ):
        tela._selecionar_aba(8)
        esperar_threads(tela)


def test_aba_backup_mostra_alerta_do_backend(esperar_threads):
    tela = _tela_configuracoes(admin=True)

    _carregar_aba_backup(tela, {
        "itens": [],
        "pasta": r"C:\Backups",
        "copia_externa": None,
        "alerta": "Os backups estão guardados só neste PC.",
    }, esperar_threads)

    assert tela.lbl_alerta_backup.isHidden() is False
    assert "só neste PC" in tela.lbl_alerta_backup.text()
    assert tela.lbl_copia_externa.isHidden() is True


def test_aba_backup_sem_alerta_mostra_copia_externa(esperar_threads):
    tela = _tela_configuracoes(admin=True)

    _carregar_aba_backup(tela, {
        "itens": [],
        "pasta": r"C:\Backups",
        "copia_externa": r"C:\OneDrive\VertexERP-Backups",
        "alerta": None,
    }, esperar_threads)

    assert tela.lbl_alerta_backup.isHidden() is True
    assert tela.lbl_copia_externa.isHidden() is False
    assert "OneDrive" in tela.lbl_copia_externa.text()


def test_faixa_aviso_backup_aparece_so_com_alerta():
    from telas.principal import FaixaAvisoBackup

    faixa = FaixaAvisoBackup()
    assert faixa.isHidden() is True

    faixa.definir_status({"alerta": "O último backup automático falhou: x"})
    assert faixa.isHidden() is False
    assert "falhou" in faixa.lbl_mensagem.text()

    faixa.definir_status({"alerta": None})
    assert faixa.isHidden() is True


def test_escolher_pasta_da_copia(esperar_threads):
    tela = _tela_configuracoes(admin=True)
    assert tela.bt_escolher_pasta.isHidden() is False
    escolher = "telas.configuracoes.backup.QFileDialog.getExistingDirectory"
    servico = "telas.configuracoes.backup.backup_service.escolher_pasta_da_copia"
    resposta = {"itens": [], "pasta": r"C:\Backups", "copia_externa": r"C:\OneDrive\Backup Vertex", "alerta": None}

    with mock.patch(escolher, return_value=""), mock.patch(servico) as chamar:
        tela.bt_escolher_pasta.click()  # fechou a janela sem escolher
        chamar.assert_not_called()

    with mock.patch(escolher, return_value="C:/OneDrive"), \
         mock.patch(servico, return_value=resposta) as chamar, \
         mock.patch("telas.configuracoes.backup.informar") as avisar:
        tela.bt_escolher_pasta.click()
        assert not tela.bt_escolher_pasta.isEnabled()
        esperar_threads(tela)
    chamar.assert_called_once_with("C:/OneDrive")
    assert "Backup Vertex" in avisar.call_args.args[2]
    assert "Backup Vertex" in tela.lbl_copia_externa.text()
    assert tela.bt_escolher_pasta.isEnabled()


def test_em_outro_caixa_manda_ir_ao_computador_principal():
    with mock.patch("telas.configuracoes.backup.servidor_local.usando_este_pc", return_value=False):
        tela = _tela_configuracoes(admin=True)
    assert tela.bt_escolher_pasta.isHidden() is True
    assert "computador principal" in tela.lbl_onde_copiar.text()
