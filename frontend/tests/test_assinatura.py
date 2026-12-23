"""Mensalidade do Vertex: faixa de aviso, menu e pagina Assinatura."""
from unittest import mock

import pytest

from services import licenca_service
from telas.assinatura import PaginaAssinatura, texto_economia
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


def test_assinar_abre_a_fatura_no_navegador(esperar_threads):
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 100.0, "anual": 1000.0})
    with mock.patch("telas.assinatura.licenca_service.assinar", return_value="https://asaas/f") as assinar, \
         mock.patch("telas.assinatura.QDesktopServices.openUrl") as abrir, \
         mock.patch("telas.assinatura.informar"):
        pagina.bt_anual.click()  # sem dados: nao chama
        assinar.assert_not_called()
        pagina.txt_nome.setText("Loja")
        pagina.txt_documento.setText("12345678909")
        pagina.txt_email.setText("a@b.co")
        pagina.bt_anual.click()
        esperar_threads(pagina)
    assinar.assert_called_once_with("ANUAL", "Loja", "12345678909", "a@b.co")
    assert abrir.call_args.args[0].toString() == "https://asaas/f"
    assert pagina.bt_anual.isEnabled()
