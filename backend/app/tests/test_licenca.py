import base64
import json
from datetime import date, datetime, timedelta
from unittest import mock

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.models.licenca import Licenca
from app.services import licenca_service
from app.services.licenca_service import LicencaService

LOJA = "11111111-2222-4333-8444-555555555555"
CHAVE = Ed25519PrivateKey.generate()
HOJE = date.today()


def dias(n):
    return HOJE + timedelta(days=n)


def token(pago_ate, plano="MENSAL", instalacao=LOJA, emitido=HOJE, chave=CHAVE, **extra):
    def b64(b):
        return base64.urlsafe_b64encode(b).decode().rstrip("=")
    corpo = b64(json.dumps({
        "instalacao": instalacao, "plano": plano,
        "pago_ate": pago_ate.isoformat(), "emitido_em": emitido.isoformat(), **extra,
    }).encode())
    return f"{corpo}.{b64(chave.sign(corpo.encode()))}"


@pytest.fixture()
def ligada(monkeypatch):
    publica = CHAVE.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    monkeypatch.setattr(licenca_service, "URL_SERVIDOR", "https://licencas.teste")
    monkeypatch.setattr(licenca_service, "CHAVE_PUBLICA", base64.b64encode(publica).decode())


def gravar(db, **campos):
    db.add(Licenca(**{"id": 1, "instalacao_id": LOJA,
                      "inicio_teste": HOJE, **campos}))
    db.commit()


def vender(client, headers, produto):
    return client.post("/vendas/", headers=headers, json={
        "itens": [{"produto_id": produto.id, "quantidade": 1, "valor_unitario": 20.0}],
        "forma_pagamento": "PIX",
    })


def test_desligada_nao_atrapalha(client, auth_headers, db, produto, caixa_aberto):
    gravar(db, inicio_teste=dias(-999))
    assert client.get("/licenca/", headers=auth_headers).json()["situacao"] == "DESLIGADA"
    assert vender(client, auth_headers, produto).status_code == 201


@pytest.mark.parametrize("passados,situacao,vende", [
    (0, "TESTE", True), (30, "TESTE", True), (31, "ATRASADA", True),
    (40, "ATRASADA", True), (41, "LIMITADA", False),
])
def test_periodo_gratis(db, ligada, passados, situacao, vende):
    gravar(db, inicio_teste=dias(-passados))
    r = LicencaService.situacao(db)
    assert (r["situacao"], r["pode_vender"]) == (situacao, vende)


@pytest.mark.parametrize("vence,situacao,avisa", [
    (6, "ATIVA", False), (5, "ATIVA", True), (0, "ATIVA", True),
    (-1, "ATRASADA", True), (-10, "ATRASADA", True), (-11, "LIMITADA", True),
])
def test_mensalidade(db, ligada, vence, situacao, avisa):
    gravar(db, token=token(dias(vence), emitido=dias(-60)))
    r = LicencaService.situacao(db)
    assert (r["situacao"], bool(r["aviso"])) == (situacao, avisa)


def test_vitalicia_nunca_trava_nem_sem_internet(db, ligada):
    gravar(db, inicio_teste=dias(-999), token=token(date(2099, 12, 31), "VITALICIO", emitido=dias(-900)))
    r = LicencaService.situacao(db)
    assert (r["situacao"], r["pode_vender"], r["aviso"]) == ("ISENTA", True, None)


def test_vitalicia_de_outra_loja_nao_serve(db, ligada):
    gravar(db, inicio_teste=dias(-999), token=token(date(2099, 12, 31), "VITALICIO", instalacao="outra"))
    assert LicencaService.situacao(db)["pode_vender"] is False


def test_situacao_traz_o_codigo_da_loja(db, ligada):
    gravar(db)
    assert LicencaService.situacao(db)["codigo"] == LOJA


def test_token_forjado_ou_de_outra_loja_nao_vale(ligada):
    bom = token(dias(30))
    assert LicencaService.ler_token(bom, LOJA)
    ruins = [
        token(dias(30), chave=Ed25519PrivateKey.generate()),
        token(dias(30), instalacao="outra"),
        token(dias(900)).split(".")[0] + "." + bom.split(".")[1],
        "lixo", "a.b", "é.é", "", None,
    ]
    for ruim in ruins:
        assert LicencaService.ler_token(ruim, LOJA) is None, ruim


def test_relogio_atrasado_nao_estica_o_prazo(db, ligada):
    gravar(db, token=token(dias(-20)))
    assert LicencaService.situacao(db, hoje=dias(-25))["situacao"] == "LIMITADA"


def test_relogio_atrasado_sem_internet_nao_estica_o_periodo_gratis(db, ligada):
    gravar(db)
    LicencaService.registrar_data(db, hoje=dias(20))
    LicencaService.registrar_data(db, hoje=dias(1))
    assert LicencaService.dias_gratis(db, hoje=dias(1)) == 10
    LicencaService.registrar_data(db, hoje=dias(41))
    assert LicencaService.situacao(db, hoje=dias(1))["pode_vender"] is False


def test_servidor_acerta_relogio_que_esteve_adiantado(client, auth_headers, db, ligada):
    gravar(db)
    LicencaService.registrar_data(db, hoje=dias(900))
    assert LicencaService.situacao(db)["pode_vender"] is False
    with _resposta({"token": token(dias(30), plano="TESTE")}):
        r = client.post("/licenca/verificar", headers=auth_headers).json()
    assert (r["situacao"], r["pode_vender"]) == ("TESTE", True)


def test_limitada_bloqueia_so_venda_nova(client, auth_headers, db, produto, cliente, caixa_aberto, ligada):
    gravar(db, inicio_teste=dias(-41))
    r = vender(client, auth_headers, produto)
    assert r.status_code == 402
    assert "escolha um plano" in r.json()["detail"]
    fiado = {"cliente_id": cliente.id, "tipo": "COMPRA", "valor": 50.0}
    r = client.post("/fiado/movimentos", json={**fiado, "registrar_venda": True}, headers=auth_headers)
    assert r.status_code == 402
    # divida anterior e recebimento continuam
    assert client.post("/fiado/movimentos", json=fiado, headers=auth_headers).status_code == 200
    r = client.post("/fiado/movimentos", headers=auth_headers, json={
        **fiado, "tipo": "PAGAMENTO", "valor": 20.0, "forma_pagamento": "PIX"})
    assert r.status_code == 200
    for rota in ("/vendas/", "/clientes/", "/produtos/", "/caixa/aberto"):
        assert client.get(rota, headers=auth_headers).status_code == 200, rota
    assert client.post("/caixa/fechar", json={}, headers=auth_headers).status_code == 200


def _resposta(corpo, status=200):
    return mock.patch.object(
        licenca_service.requests, "post",
        return_value=mock.Mock(status_code=status, json=lambda: corpo),
    )


def test_pagar_libera_na_hora(client, auth_headers, db, produto, caixa_aberto, ligada):
    gravar(db, inicio_teste=dias(-41))
    with _resposta({"token": token(dias(30))}) as post:
        r = client.post("/licenca/verificar", headers=auth_headers)
    assert r.json()["situacao"] == "ATIVA"
    assert post.call_args.kwargs["json"] == {"instalacao": LOJA}
    assert vender(client, auth_headers, produto).status_code == 201


def test_informa_a_versao_instalada(client, auth_headers, db, ligada, monkeypatch, tmp_path):
    gravar(db)
    monkeypatch.setenv("VERTEXERP_INSTALL_DIR", str(tmp_path))
    for conteudo, esperado in ((None, {}), ("2026.12.24.170\n", {"versao": "2026.12.24.170"})):
        if conteudo:
            (tmp_path / "versao.txt").write_text(conteudo, encoding="utf-8")
        with _resposta({"token": token(dias(30))}) as post:
            assert client.post("/licenca/verificar", headers=auth_headers).status_code == 200
        assert post.call_args.kwargs["json"] == {"instalacao": LOJA, **esperado}


def test_resposta_invalida_nao_apaga_o_que_vale(client, auth_headers, db, ligada):
    gravar(db, token=token(dias(30)))
    for corpo, status in (({"token": "lixo"}, 200), ({"erro": "fora"}, 502), ([], 200)):
        with _resposta(corpo, status):
            assert client.post("/licenca/verificar", headers=auth_headers).status_code == 400
    assert client.get("/licenca/", headers=auth_headers).json()["situacao"] == "ATIVA"


def test_assinar_so_admin_e_so_https(client, auth_headers, auth_headers_comum, db, ligada):
    dados = {"plano": "ANUAL", "nome": "Loja", "cpf_cnpj": "123.456.789-09", "email": "a@b.co"}
    assert client.post("/licenca/assinar", json=dados, headers=auth_headers_comum).status_code == 403
    with _resposta({"url": "https://asaas/f"}) as post:
        r = client.post("/licenca/assinar", json=dados, headers=auth_headers)
    assert r.json() == {"url": "https://asaas/f"}
    assert post.call_args.kwargs["json"]["cpf_cnpj"] == "12345678909"
    with _resposta({"url": "file:///c:/x.exe"}):
        assert client.post("/licenca/assinar", json=dados, headers=auth_headers).status_code == 400


@pytest.mark.parametrize("campos,esperado", [
    ({}, 30), ({"inicio_teste": dias(-29)}, 1), ({"inicio_teste": dias(-31)}, None),
    ({"token": token(date(2099, 12, 31), "VITALICIO")}, None), ({"token": token(dias(20))}, None),
])
def test_convite_do_login_sem_autenticacao(client, db, ligada, campos, esperado):
    gravar(db, **campos)
    r = client.get("/licenca/convite")
    assert r.status_code == 200
    assert r.json() == {"dias_gratis": esperado}


def test_convite_com_cobranca_desligada(client):
    assert client.get("/licenca/convite").json() == {"dias_gratis": None}


@pytest.mark.parametrize("situacao,assinou_ha,minutos", [
    ("ATIVA", None, 360), ("TESTE", None, 360), (None, None, 360),
    ("ATRASADA", None, 15), ("LIMITADA", None, 15),
    ("TESTE", timedelta(days=1), 15), ("ATIVA", timedelta(days=5), 360),
])
def test_confere_mais_vezes_enquanto_espera_pagamento(monkeypatch, situacao, assinou_ha, minutos):
    agora = datetime(2026, 12, 23, 12)
    monkeypatch.setattr(licenca_service, "_assinou_em", assinou_ha and agora - assinou_ha)
    assert licenca_service._intervalo(situacao, agora) == minutos * 60


@pytest.mark.parametrize("rota,corpo,renova", [
    ("trocar", {"plano": "ANUAL"}, "ANUAL"), ("cancelar", {}, None),
])
def test_trocar_e_cancelar_mantem_o_que_foi_pago(client, auth_headers, db, ligada, rota, corpo, renova):
    gravar(db)
    chamadas = []

    def servidor(url, json=None, timeout=None):
        chamadas.append((url.rsplit("/", 1)[1], json))
        publicado = {"ok": True}
        if url.endswith("/licenca"):
            publicado = {"token": token(dias(20), renova=renova)}
        return mock.Mock(status_code=200, json=lambda: publicado)

    with mock.patch.object(licenca_service.requests, "post", side_effect=servidor):
        r = client.post(f"/licenca/{rota}", headers=auth_headers, json=corpo)
    assert r.status_code == 200, r.text
    assert (r.json()["situacao"], r.json()["vence_em"], r.json()["renova"]) == ("ATIVA", dias(20).isoformat(), renova)
    assert chamadas == [(rota, {"instalacao": LOJA, **corpo}), ("licenca", {"instalacao": LOJA})]


def test_trocar_e_cancelar_so_admin(client, ligada):
    assert client.post("/licenca/trocar", json={"plano": "ANUAL"}).status_code in (401, 403)
    assert client.post("/licenca/cancelar", json={}).status_code in (401, 403)
