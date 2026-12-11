"""Auditoria 11/12/2026: regra de senha, 400 x 500, /docs fechado, limite de
login por IP."""
import pytest

import main as app_main
from app.auth import rate_limit


@pytest.fixture(autouse=True)
def _limpa_rate_limit():
    rate_limit._falhas.clear()
    rate_limit._bloqueados.clear()
    yield
    rate_limit._falhas.clear()
    rate_limit._bloqueados.clear()


@pytest.mark.parametrize("senha,trecho", [
    ("curta1", "pelo menos 8"),
    ("aaaaaaaaaa", "fácil demais"),
    ("12345678", "fácil demais"),
    ("x" * 73, "no máximo 72"),
])
def test_cadastro_recusa_senha_fraca(client, auth_headers, senha, trecho):
    r = client.post(
        "/users/",
        json={"nome": "Fraco", "email": "fraco@vertex.com", "senha": senha},
        headers=auth_headers,
    )
    assert r.status_code == 400
    assert trecho in r.json()["detail"]


def test_troca_e_redefinicao_exigem_senha_forte(client, auth_headers, usuario_comum):
    r = client.put(
        "/auth/senha",
        json={"senha_atual": "senha123456", "senha_nova": "1234"},
        headers=auth_headers,
    )
    assert r.status_code == 400 and "pelo menos 8" in r.json()["detail"]

    r = client.put(
        f"/users/{usuario_comum.id}/senha",
        json={"senha_nova": "abc"},
        headers=auth_headers,
    )
    assert r.status_code == 400 and "pelo menos 8" in r.json()["detail"]


def test_erro_de_regra_e_400_e_bug_e_500_generico(client):
    @app_main.app.get("/__teste_regra")
    def _regra():
        raise Exception("Regra de negócio quebrada.")

    @app_main.app.get("/__teste_bug")
    def _bug():
        raise KeyError("segredo-interno-do-banco")

    r = client.get("/__teste_regra")
    assert r.status_code == 400 and r.json()["detail"] == "Regra de negócio quebrada."

    r = client.get("/__teste_bug")
    assert r.status_code == 500
    assert "segredo-interno" not in r.text
    assert "Erro interno" in r.json()["detail"]


def test_docs_ficam_fechados(client):
    for caminho in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(caminho).status_code == 404
    assert client.get("/").status_code == 200  # health check do launcher


def test_bloqueio_vale_pro_par_ip_email_nao_pra_outro_ip():
    for _ in range(rate_limit.MAX_TENTATIVAS):
        rate_limit.registrar_falha("dono@loja.com", "10.0.0.5")

    assert rate_limit.segundos_ate_desbloquear("dono@loja.com", "10.0.0.5") > 0
    # o dono, em outro computador, nao fica travado por quem errou la
    assert rate_limit.segundos_ate_desbloquear("dono@loja.com", "10.0.0.9") == 0


def test_ip_que_troca_de_email_tambem_e_barrado():
    for i in range(rate_limit.MAX_TENTATIVAS_POR_IP):
        rate_limit.registrar_falha(f"alvo{i}@loja.com", "10.0.0.7")

    assert rate_limit.segundos_ate_desbloquear("qualquer@loja.com", "10.0.0.7") > 0
    assert rate_limit.segundos_ate_desbloquear("qualquer@loja.com", "10.0.0.8") == 0


def test_sem_ip_continua_bloqueando_so_por_email():
    for _ in range(rate_limit.MAX_TENTATIVAS):
        rate_limit.registrar_falha("a@loja.com")
    assert rate_limit.segundos_ate_desbloquear("a@loja.com") > 0
