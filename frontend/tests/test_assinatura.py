"""Mensalidade do Vertex: faixa de aviso, menu e pagina Assinatura."""
from datetime import date, timedelta
from unittest import mock

import pytest
from PySide6.QtWidgets import QDialog, QWidget

from services import api
from design.header import Header
from design.login_visual import FundoLogin
from design.navegacao import BarraMenu
from telas.boas_vindas import PASSOS, PassoAPasso
from telas.assinatura import DialogoAssinar, DialogoMudarPlano, avisar_bloqueio, PaginaAssinatura, resumo_situacao, texto_economia
from telas.principal import ITENS_MENU, FaixaAvisoAssinatura, PrincipalWindow

ATRASADA = {"situacao": "ATRASADA", "plano": "MENSAL", "vence_em": "2027-02-01",
            "pode_vender": True, "aviso": "A mensalidade venceu."}
LIMITADA = {**ATRASADA, "situacao": "LIMITADA", "pode_vender": False}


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


def test_pagamento_confirmado_avisa_a_janela():
    pagina = PaginaAssinatura()
    recebidos = []
    pagina.situacao_mudou.connect(recebidos.append)
    pagina._ao_situacao(ATRASADA)
    assert recebidos == [ATRASADA]


def test_economia_do_anual():
    assert "118,80" in texto_economia(59.90, 600)
    assert "60,00" in texto_economia(59.90, 54.90 * 12)
    assert texto_economia(100, 1200) == ""


@pytest.mark.parametrize("dados,selo,trecho", [
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"}, "Período grátis", "Faltam 30 dias grátis"),
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2026-12-24"}, "Período grátis", "Falta 1 dia grátis"),
    ({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2026-12-23"}, "Período grátis", "último dia"),
    ({"situacao": "ATIVA", "plano": "ANUAL", "renova": "ANUAL", "vence_em": "2027-12-23"}, "Em dia", "Plano anual"),
    ({"situacao": "ATIVA", "plano": "ANUAL", "renova": None, "vence_em": "2027-12-23"}, "Cancelada", "Plano anual"),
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
    assert all(pagina.cartoes[p].botao.isEnabled() for p in ("MENSAL", "ANUAL"))
    assert pagina.cartoes["PARCELADO"].isHidden()  # servidor sem o preco da parcela


PRECOS = {"mensal": 59.9, "anual": 599.0, "parcela": 54.9}


def test_vitrine_com_o_anual_em_12x():
    pagina = PaginaAssinatura()
    pagina._ao_planos(PRECOS)
    pagina._ao_situacao({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"})
    cartao = pagina.cartoes["PARCELADO"]
    assert not cartao.isHidden() and cartao.botao.isEnabled()
    assert cartao.lbl_preco.text().startswith("12x") and "54,90" in cartao.lbl_preco.text()
    assert "658,80" in cartao.lbl_equivale.text() and "60,00" in cartao.selo.text()
    assert "119,80" in pagina.cartoes["ANUAL"].selo.text()
    pagina._ao_situacao({"situacao": "ISENTA", "plano": "VITALICIO"})
    assert cartao.isHidden()


@pytest.mark.parametrize("faltam,avisa", [(200, False), (20, True)])
def test_quem_pagou_em_12x_nao_aparece_como_cancelado(faltam, avisa):
    pagina = PaginaAssinatura()
    pagina._ao_planos(PRECOS)
    vence = (date.today() + timedelta(days=faltam)).isoformat()
    pagina._ao_situacao({"situacao": "ATIVA", "plano": "PARCELADO", "renova": None, "vence_em": vence})
    painel = pagina.painel
    assert painel.selo.text() == "Em dia" and painel.lbl_plano.text() == "Plano anual em 12x"
    assert painel._datas[1][1].text() == "Você escolhe"
    assert painel.aviso.isHidden() is not avisa
    if avisa:
        assert painel.bt_principal.text() == "Renovar anual em 12x" and painel.bt_principal.isEnabled()
    assert pagina.cartoes["PARCELADO"].botao.text() == "Plano atual"
    assert not pagina.cartoes["PARCELADO"].botao.isEnabled()
    assert pagina.bt_cancelar.isHidden() and pagina.bt_fatura.isHidden()


def test_dialogo_do_12x_mostra_o_total():
    from PySide6.QtWidgets import QLabel
    dialogo = DialogoAssinar("PARCELADO", 54.9)
    textos = " ".join(r.text() for r in dialogo.findChildren(QLabel))
    assert "12x de" in textos and "658,80" in textos and "limite" in textos and "Pix" not in textos


def test_assinante_ve_o_seu_plano_e_pode_trocar():
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    pagina._ao_situacao({"situacao": "ATIVA", "plano": "MENSAL", "renova": "MENSAL", "vence_em": "2027-01-22"})
    painel, cartoes = pagina.painel, pagina.cartoes
    assert pagina.cartao_situacao.isHidden() and not painel.isHidden()
    assert painel.lbl_plano.text() == "Plano mensal" and "59,90" in painel.lbl_preco.text()
    assert painel._datas[0][1].text() == "22/01/2027"
    assert painel.aviso.isHidden()  # em dia: nada a resolver
    # os planos continuam na tela, com o dele marcado
    assert not any(cartoes[p].isHidden() for p in ("MENSAL", "ANUAL"))
    assert cartoes["MENSAL"].selo.text() == "Seu plano" and not cartoes["MENSAL"].botao.isEnabled()
    assert "118,80" in cartoes["ANUAL"].selo.text()
    assert cartoes["ANUAL"].botao.text() == "Trocar para o anual" and cartoes["ANUAL"].botao.isEnabled()
    assert not pagina.bt_cancelar.isHidden() and not pagina.bt_fatura.isHidden()


@pytest.mark.parametrize("mudanca,data2,principal,anual", [
    ({"renova": None}, "Nenhuma", ("Reativar mensal", "MENSAL"), "Assinar anual"),
    ({"renova": "ANUAL"}, "01/03/2027", ("Continuar no mensal", "MENSAL"), "Já escolhido"),
    ({"situacao": "ATRASADA", "limita_em": "2027-03-11"}, "11/03/2027",
     ("Pagar agora", "MENSAL"), "Trocar para o anual"),
    ({"situacao": "LIMITADA", "renova": None}, "Bloqueadas", ("Pagar agora", "MENSAL"), "Assinar anual"),
    ({"plano": "ANUAL", "renova": "ANUAL"}, "01/03/2027", None, "Plano atual"),
])
def test_painel_do_assinante(mudanca, data2, principal, anual):
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    pagina._ao_situacao({**PAGA, **mudanca})
    painel, pedidos = pagina.painel, []
    painel.escolher.disconnect()
    painel.escolher.connect(pedidos.append)
    assert painel._datas[1][1].text() == data2
    assert painel.aviso.isHidden() is (principal is None)
    if principal:
        assert painel.bt_principal.text() == principal[0]
        painel.bt_principal.click()
        assert pedidos == [principal[1]]
    botao = pagina.cartoes["ANUAL"].botao
    assert botao.text() == anual
    assert botao.isEnabled() is (anual not in ("Já escolhido", "Plano atual"))


def test_enter_nao_confirma_a_mudanca_de_plano():
    dialogo = DialogoMudarPlano("Cancelar", "x", (("Agora", "y"),), "Cancelar assinatura", "Manter", perigo=True)
    assert not dialogo.bt_confirmar.autoDefault() and not dialogo.bt_confirmar.isDefault()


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
    ativa = {"situacao": "ATIVA", "plano": "ANUAL", "renova": "ANUAL", "vence_em": "2027-12-23"}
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
    assert not informar.called  # pagamento novo: o aviso grande e' da janela principal
    assert pagina.bt_verificar.isEnabled()


def _header(admin):
    with mock.patch.object(Header, "_atualizar_contagem_aprovacoes"), \
         mock.patch.object(Header, "_atualizar_contagem_notificacoes"):
        header = Header("Loja", "Ana", "Dona", admin=admin, na_barra=True)
    for timer in (header._timer_aprovacoes, header._timer_notificacoes, header._timer_relogio):
        if timer:
            timer.stop()
    return header


def _em(dias):
    return (date.today() + timedelta(days=dias)).isoformat()


@pytest.mark.parametrize("dados,admin,texto", [
    ({"situacao": "TESTE", "vence_em": _em(30)}, True, "30 dias grátis"),
    ({"situacao": "TESTE", "vence_em": _em(1)}, True, "1 dia grátis"),
    ({"situacao": "LIMITADA", "plano": "TESTE"}, True, "Escolher plano"),
    ({"situacao": "ATRASADA", "plano": "MENSAL"}, True, "Renovar plano"),
    ({"situacao": "TESTE", "vence_em": _em(30)}, False, None),
    ({"situacao": "ATIVA", "plano": "ANUAL"}, True, "Plano anual"),
    ({"situacao": "ATIVA", "plano": "ANUAL"}, False, None),
    ({"situacao": "ISENTA"}, True, None),
    ({"situacao": "DESLIGADA"}, True, None),
])
def test_botao_do_plano_na_barra(dados, admin, texto):
    header = _header(admin)
    header.definir_assinatura(dados)
    assert header.bt_plano.isHidden() is (texto is None)
    if texto:
        assert header.bt_plano.text() == texto
        header.compactar(True)
        assert header.bt_plano.text() == ""


def test_passo_a_passo_abre_cada_tela_e_termina_nos_produtos():
    janela = QWidget()
    janela.resize(1400, 800)
    menu = BarraMenu(ITENS_MENU, lambda c: True)
    abertas, fim = [], []
    passo = PassoAPasso(janela, menu, PASSOS, abertas.append, 30, "22/01/2027", "Ana")
    passo.terminou.connect(fim.append)
    assert "Ana" in passo.lbl_titulo.text()
    assert "30 dias grátis" in passo.lbl_texto.text()
    for _ in range(len(PASSOS)):
        passo.avancar()
    assert abertas == [p[0] for p in PASSOS]
    passo.avancar()
    assert fim == ["produtos"]


def test_passo_a_passo_sem_periodo_gratis_nao_fala_dele():
    janela = QWidget()
    passo = PassoAPasso(janela, BarraMenu(ITENS_MENU, lambda c: True), PASSOS, lambda c: None)
    fim = []
    passo.terminou.connect(fim.append)
    assert "grátis" not in passo.lbl_texto.text()
    passo.pular()
    assert fim == ["dashboard"]


@pytest.mark.parametrize("situacao,admin,vista,abre", [
    ("TESTE", True, False, True), ("TESTE", True, True, False),
    ("TESTE", False, False, False), ("ATIVA", True, False, False),
])
def test_boas_vindas_uma_vez_so_pro_admin_no_periodo_gratis(situacao, admin, vista, abre):
    janela = mock.Mock(_admin=admin, _usuario_id=1)
    janela.menu.atual = "dashboard"
    with mock.patch("telas.principal.preferencias_service") as prefs, \
         mock.patch("telas.principal.QApplication.activeModalWidget", return_value=None):
        prefs.carregar.return_value = vista
        PrincipalWindow._ao_licenca(janela, {"situacao": situacao})
    assert janela._abrir_passo_a_passo.called is abre
    assert prefs.salvar.called is abre


@pytest.mark.parametrize("dias,mostra", [(30, True), (1, True), (0, False), (None, False)])
def test_login_mostra_os_dias_gratis(dias, mostra):
    fundo = FundoLogin()
    fundo.mostrar_gratis(dias)
    fundo.parar_animacao()
    assert bool(fundo.selo) is mostra
    assert hasattr(fundo, "card_como") is mostra


@pytest.mark.parametrize("admin,resposta,abre", [(True, 1, True), (True, 0, False), (False, 1, False)])
def test_bloqueio_leva_pros_planos(admin, resposta, abre):
    janela = QWidget()
    janela._abrir_assinatura = mock.Mock()
    with mock.patch("telas.assinatura.usuario_e_admin", return_value=admin), \
         mock.patch("telas.assinatura.DialogoBloqueio.exec", return_value=resposta):
        assert avisar_bloqueio(QWidget(janela)) is abre
    assert janela._abrir_assinatura.called is abre


@pytest.mark.parametrize("status,corpo,esperado", [
    (200, {"dias_gratis": 30}, 30), (200, {"dias_gratis": None}, None), (404, {}, None),
])
def test_dias_gratis_antes_de_entrar(monkeypatch, status, corpo, esperado):
    monkeypatch.setattr(api, "TOKEN", None)  # no login ninguem entrou ainda
    resposta = mock.Mock(status_code=status, json=lambda: corpo)
    with mock.patch.object(api, "_requisitar", return_value=resposta):
        assert api.dias_gratis() == esperado


@pytest.mark.parametrize("tela", ["login", "cadastro_inicial"])
def test_telas_de_entrada_pedem_e_mostram_os_dias(esperar_threads, tela):
    from telas.cadastro_inicial import CadastroInicialWindow
    from telas.login import LoginWindow
    with mock.patch.object(api, "dias_gratis", return_value=30):
        janela = {"login": LoginWindow, "cadastro_inicial": CadastroInicialWindow}[tela]()
        esperar_threads(janela)
    assert janela._fundo.selo == "30 dias grátis"
    janela.close()


def test_loja_vitalicia_nao_ve_planos():
    pagina = PaginaAssinatura()
    pagina._ao_situacao({"situacao": "ISENTA", "plano": "VITALICIO", "codigo": "abc-1"})
    assert pagina.selo.text() == "Acesso vitalício"
    assert all(c.isHidden() for c in pagina.cartoes.values())
    pagina._ao_situacao({"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"})
    assert not any(pagina.cartoes[p].isHidden() for p in ("MENSAL", "ANUAL"))


PAGA = {"situacao": "ATIVA", "plano": "MENSAL", "renova": "MENSAL", "vence_em": "2027-03-01", "pode_vender": True, "aviso": None}


@pytest.mark.parametrize("antes", [
    LIMITADA,
    {"situacao": "TESTE", "plano": "TESTE", "vence_em": "2027-01-22"},
    {**PAGA, "vence_em": "2027-02-01"},  # renovacao antes de vencer
])
def test_pagamento_libera_sozinho(esperar_threads, antes):
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    pagina._ao_situacao(antes)
    with mock.patch("telas.assinatura.DialogoAssinar") as dialogo, \
         mock.patch("telas.assinatura.QDesktopServices.openUrl"):
        dialogo.return_value.exec.return_value = QDialog.Accepted
        dialogo.return_value.url = "https://exemplo.test/fatura"
        pagina._assinar("MENSAL")
    assert pagina._timer_pagamento.isActive()

    recebidos = []
    pagina.situacao_mudou.connect(recebidos.append)
    with mock.patch("telas.assinatura.licenca_service.verificar") as verificar, \
         mock.patch("telas.assinatura.informar") as avisar:
        verificar.return_value = antes
        pagina._conferir_pagamento()
        esperar_threads(pagina)
        verificar.side_effect = Exception("sem internet")
        pagina._conferir_pagamento()
        esperar_threads(pagina)
        # ainda nao caiu: nao incomoda e continua esperando
        assert not avisar.called and not recebidos and pagina._timer_pagamento.isActive()

        verificar.side_effect = None
        verificar.return_value = PAGA
        pagina._conferir_pagamento()
        esperar_threads(pagina)
    assert recebidos == [PAGA]  # quem mostra o aviso grande e' a janela principal
    assert not pagina._timer_pagamento.isActive()


@pytest.mark.parametrize("visto,dados,admin,avisa", [
    (["TESTE", "2027-03-01"], PAGA, True, True),
    (["MENSAL", "2027-02-01"], PAGA, True, True),
    (["MENSAL", "2027-03-01"], PAGA, True, False),  # ja' avisou
    (None, PAGA, True, False),  # primeira vez neste PC: nao sabe se e' novo
    (["TESTE", "2027-01-22"], PAGA, False, False),
    (["MENSAL", "2027-02-01"], ATRASADA, True, False),
])
def test_pagamento_efetuado_avisa_uma_vez(visto, dados, admin, avisa):
    janela = mock.Mock(_admin=admin, _usuario_id=1)
    guardado = {"assinatura_vista": visto}
    with mock.patch("telas.principal.preferencias_service") as prefs, \
         mock.patch("telas.principal.DialogoPagamentoEfetuado") as dialogo:
        prefs.carregar.side_effect = lambda _u, nome, padrao=None: guardado.get(nome)
        prefs.salvar.side_effect = lambda _u, nome, valor: guardado.__setitem__(nome, valor)
        PrincipalWindow._avisar_pagamento(janela, dados)
        PrincipalWindow._avisar_pagamento(janela, dados)
    assert dialogo.call_count == int(avisa)


@pytest.mark.parametrize("resposta", [QDialog.Accepted, QDialog.Rejected])
def test_trocar_e_cancelar_pedem_confirmacao(esperar_threads, resposta):
    pagina = PaginaAssinatura()
    pagina._ao_planos({"mensal": 59.9, "anual": 600.0})
    pagina._ao_situacao(PAGA)
    trocada, cancelada = {**PAGA, "renova": "ANUAL"}, {**PAGA, "renova": None}
    with mock.patch("telas.assinatura.licenca_service") as servico, \
         mock.patch("telas.assinatura.informar"), \
         mock.patch("telas.assinatura.DialogoMudarPlano") as pergunta:
        pergunta.return_value.exec.return_value = resposta
        servico.trocar.return_value = trocada
        servico.cancelar.return_value = cancelada
        pagina.cartoes["ANUAL"].botao.click()
        esperar_threads(pagina)
        assert "600,00" in pergunta.call_args[0][1] and "01/03/2027" in str(pergunta.call_args[0][2])
        if resposta == QDialog.Rejected:
            assert not servico.trocar.called
        else:
            servico.trocar.assert_called_once_with("ANUAL")
            assert pagina.painel.bt_principal.text() == "Continuar no mensal"
            assert "plano anual" in pagina.lbl_detalhe.text()
        pagina.bt_cancelar.click()
        esperar_threads(pagina)
        assert servico.cancelar.called is (resposta == QDialog.Accepted)
    if resposta == QDialog.Accepted:
        assert pagina.selo.text() == "Cancelada"
        assert pagina.bt_cancelar.isHidden()
        assert pagina.painel.bt_principal.text() == "Reativar mensal"
