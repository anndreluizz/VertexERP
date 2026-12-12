"""Rotas que antes so' pediam login agora exigem permissao."""


def test_comum_nao_importa_csv(client, auth_headers_comum):
    r = client.post(
        "/produtos/importar-csv/confirmar", json={"linhas": []},
        headers=auth_headers_comum,
    )
    assert r.status_code == 403


def test_comum_nao_finaliza_nem_cancela_contagem(client, auth_headers_comum):
    for acao in ("finalizar", "cancelar"):
        r = client.post(
            f"/estoque/contagens/1/{acao}", headers=auth_headers_comum
        )
        assert r.status_code == 403


def test_comum_nao_mexe_em_cadastros_financeiros(client, auth_headers_comum):
    for rota in ("/categorias-despesa/", "/centros-custo/", "/planos-conta/"):
        r = client.post(rota, json={"nome": "x"}, headers=auth_headers_comum)
        assert r.status_code == 403, rota


def test_admin_continua_passando(client, auth_headers):
    r = client.post(
        "/categorias-despesa/", json={"nome": "Luz"}, headers=auth_headers
    )
    assert r.status_code == 200
