"""Mensalidade do Vertex: faixa de aviso, menu e pagina Assinatura."""
from datetime import date
from unittest import mock

import pytest

from services import licenca_service
from telas.assinatura import DialogoAssinar, PaginaAssinatura, resumo_situacao, texto_economia
from telas.principal import FaixaAvisoAssinatura
from tests.test_configuracoes_backup import _tela_configuracoes

ATRASADA = {"situacao": "ATRASADA", "plano": "MENSAL", "vence_em": "2027-02-01",
            "pode_vender": True, "aviso": "A mensalidade venceu."}
LIMITADA = {**ATRASADA, "situacao": "LIMITADA", "pode_vender": False}


@pytest.fixture(autouse=True)
def _sem_situacao_guardada():
    licenca_service._guardar({})
    yield
    licenca_service._guardar({})


@pytest.mark.parametrize("admin,dados,aparece", [
    (True, ATRASADA, True),
    (True, {**ATRASADA, "aviso": None}, False),
    (False, ATRASADA, False),
    (False, LIMITADA, True),
    (False, {}, False),
])
def test_faixa(admin, dados, aparece):
    faixa = FaixaAvisoAssinatura(admin)
    faixa.definir_status(dados)
    assert faixa.isHidden() is not aparece
    assert faixa.bt_ver.isHidden() is not admin


@pytest.mark.parametrize("situacao,admin,aparece", [
    (None, True, False), ("DESLIGADA", True, False), ("ISENTA", True, False),
    ("TESTE", True, True), ("LIMITADA", True, True), ("TESTE", False, False),
])
def test_menu_so_aparece_pra_admin_com_cobranca(situacao, admin, aparece):
    licenca_service._guardar({"situacao": situacao})
    assert _tela_configuracoes(admin=admin).bt_assinatura.isHidden() is not aparece


def test_menu_aparece_quando_a_situacao_chega_depois():
    tela = _tela_configuracoes(admin=True)
    licenca_service._guardar({"situacao": "TESTE"})
    with mock.patch("telas.configuracoes.configuracoes.usuario_e_admin", return_value=True):
        tela.atualizar_menu_assinatura()
    assert tela.bt_assinatura.isHidden() is False


def test_economia_do_anual():
    assert "118,80" in texto_economia(59.90, 600)
    assert texto_economia(100, 1200) == ""


@pytest.mark.parametrize("dados,selo,trecho", [
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"}, "Período grátis", "Faltam 30 dias grátis"),
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2026-12-24"}, "Período grátis", "Falta 1 dia grátis"),
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2026-12-23"}, "Período grátis", "último dia"),
    ({"situacao": "ATIVA", "plano": "ANUAL", "vence_em": "2027-12-23"}, "Em dia", "Plano anual"),
    (ATRASADA, "Vencida", "Plano mensal"),
    (LIMITADA, "Vendas bloqueadas", "voltar a vender"),
])
def test_resumo_da_situacao(dados, selo, trecho):
    resumo = resumo_situacao(dados, hoje=date(2026, 12, 23))
    assert resumo[0] == selo
    assert trecho in resumo[2]


def test_vitrine_de_quem_ainda_nao_assina():
    pagina = PaginaAssinatura()
    pagina._ao_situacao({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"})
    assert not pagina.cartoes["ANUAL"].botao.isEnabled()  # sem preco nao assina
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    assert "50,00" in pagina.cartoes["ANUAL"].lbl_equivale.text()
    assert "118,80" in pagina.cartoes["ANUAL"].selo.text()
    assert all(c.botao.isEnabled() for c in pagina.cartoes.values())


def test_assinante_ve_o_seu_plano_e_nao_assina_o_outro():
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    pagina._ao_situacao({"situacao": "ATIVA", "plano": "MENSAL", "vence_em": "2027-01-22"})
    assert pagina.cartoes["MENSAL"].selo.text() == "Seu plano"
    assert pagina.cartoes["MENSAL"].botao.isEnabled()
    assert not pagina.cartoes["ANUAL"].botao.isEnabled()


def test_dialogo_so_fecha_com_a_fatura_criada(esperar_threads):
    dialogo = DialogoAssinar("ANUAL", 600.0, {"nome_loja": "Loja", "cnpj_cpf": "12345678909"})
    with mock.patch("telas.assinatura.licenca_service.assinar") as assinar:
        dialogo.bt_continuar.click()  # sem e-mail: nao chama
        assinar.assert_not_called()
        assert not dialogo.lbl_erro.isHidden()
        dialogo.txt_email.setText("a@b.co")
        assinar.side_effect = Exception("Confira o CPF ou CNPJ.")
        dialogo.bt_continuar.click()
        esperar_threads(dialogo)
        assert dialogo.url is None and "CPF" in dialogo.lbl_erro.text()
        assert dialogo.bt_continuar.isEnabled()
        assinar.side_effect = None
        assinar.return_value = "https://asaas/f"
        dialogo.bt_continuar.click()
        esperar_threads(dialogo)
    assinar.assert_called_with("ANUAL", "Loja", "12345678909", "a@b.co")
    assert dialogo.url == "https://asaas/f"
    assert dialogo.result() == DialogoAssinar.Accepted


def test_assinar_abre_a_fatura_no_navegador():
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    with mock.patch("telas.assinatura.DialogoAssinar") as dialogo, \
         mock.patch("telas.assinatura.QDesktopServices.openUrl") as abrir:
        dialogo.return_value.exec.return_value = 0
        pagina.cartoes["ANUAL"].botao.click()
        abrir.assert_not_called()
        dialogo.return_value.exec.return_value = 1
        dialogo.return_value.url = "https://asaas/f"
        pagina.cartoes["ANUAL"].botao.click()
    assert abrir.call_args.args[0].toString() == "https://asaas/f"


def test_carregar_e_verificar(esperar_threads):
    pagina = PaginaAssinatura()
    ativa = {"situacao": "ATIVA", "plano": "ANUAL", "vence_em": "2027-12-23"}
    with mock.patch("telas.assinatura.licenca_service.consultar", return_value=LIMITADA), \
         mock.patch("telas.assinatura.licenca_service.planos", return_value={"mensal": 59.9, "anual": 600.0}), \
         mock.patch("telas.assinatura.configuracoes", side_effect=Exception("sem rede")), \
         mock.patch("telas.assinatura.licenca_service.verificar", return_value=ativa), \
         mock.patch("telas.assinatura.informar") as informar:
        pagina.carregar()
        esperar_threads(pagina)
        assert pagina.selo.text() == "Vendas bloqueadas"
        pagina.bt_verificar.click()
        esperar_threads(pagina)
    assert pagina.selo.text() == "Em dia"
    assert "confirmado" in informar.call_args.args[2]
    assert pagina.bt_verificar.isEnabled()
