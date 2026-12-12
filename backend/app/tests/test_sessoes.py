from datetime import datetime, timedelta

from app.models.refresh_token import RefreshToken


def test_login_devolve_refresh_token(client, usuario):
    response = client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    )

    assert response.status_code == 200

    dados = response.json()

    assert "refresh_token" in dados
    assert dados["refresh_token"]


def test_refresh_com_token_valido_gera_novo_access_token(client, usuario):
    login = client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    ).json()

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": login["refresh_token"]},
    )

    assert response.status_code == 200
    assert "access_token" in response.json()


def test_refresh_com_token_invalido_falha(client):
    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "token-que-nao-existe"},
    )

    assert response.status_code == 401


def test_refresh_com_token_expirado_falha(client, usuario, db):
    login = client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    ).json()

    sessao = (
        db.query(RefreshToken)
        .filter(RefreshToken.token == login["refresh_token"])
        .first()
    )
    sessao.expira_em = datetime.utcnow() - timedelta(days=1)
    db.commit()

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": login["refresh_token"]},
    )

    assert response.status_code == 401


def test_refresh_com_token_revogado_falha(client, usuario, auth_headers, db):
    login = client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    ).json()

    sessao = (
        db.query(RefreshToken)
        .filter(RefreshToken.token == login["refresh_token"])
        .first()
    )

    client.delete(f"/auth/sessoes/{sessao.id}", headers=auth_headers)

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": login["refresh_token"]},
    )

    assert response.status_code == 401


def test_listar_sessoes_so_mostra_as_proprias(
    client, usuario, usuario_comum, auth_headers, db
):
    sessao_do_outro = RefreshToken(
        usuario_id=usuario_comum.id,
        token="token-de-outro-usuario-listagem",
        expira_em=datetime.utcnow() + timedelta(days=90),
    )
    db.add(sessao_do_outro)
    db.commit()
    db.refresh(sessao_do_outro)

    sessoes = client.get("/auth/sessoes", headers=auth_headers).json()

    ids = [s["id"] for s in sessoes]
    assert sessao_do_outro.id not in ids


def test_listar_sessoes_nao_mostra_expirada(client, usuario, auth_headers, db):
    # segunda sessao (outro aparelho): e' ela que vai expirar -- expirar
    # a da propria auth_headers derrubaria o token usado pra listar
    outra = _login(client, usuario)

    antes = client.get("/auth/sessoes", headers=auth_headers).json()
    qtd_antes = len(antes)

    sessao = _sessao_do_refresh(db, outra["refresh_token"])
    sessao.expira_em = datetime.utcnow() - timedelta(days=1)
    db.commit()

    depois = client.get("/auth/sessoes", headers=auth_headers).json()

    assert len(depois) == qtd_antes - 1


def test_revogar_sessao_de_outro_usuario_falha(
    client, usuario, usuario_comum, auth_headers, db
):
    # cria uma sessao pro usuario_comum direto pelo banco (nao pelo
    # login dele, que geraria um token novo sem eu saber o id)
    sessao_do_outro = RefreshToken(
        usuario_id=usuario_comum.id,
        token="token-do-outro-usuario",
        expira_em=datetime.utcnow() + timedelta(days=90),
    )
    db.add(sessao_do_outro)
    db.commit()
    db.refresh(sessao_do_outro)

    # auth_headers e' do usuario (admin) tentando revogar a sessao do
    # usuario_comum -- precisa falhar, mesma checagem de posse ja
    # usada em outras entidades do sistema
    response = client.delete(
        f"/auth/sessoes/{sessao_do_outro.id}", headers=auth_headers
    )

    assert response.status_code == 404

    db.refresh(sessao_do_outro)
    assert sessao_do_outro.revogado is False


# ---- access_token preso a sessao (claim "sid") -------------------------
# Antes, encerrar uma sessao em /auth/sessoes so' impedia renovar o token:
# o access_token ja emitido seguia valendo ate expirar (24h).


def _login(client, usuario):
    return client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    ).json()


def _sessao_do_refresh(db, refresh_token):
    return (
        db.query(RefreshToken)
        .filter(RefreshToken.token == refresh_token)
        .first()
    )


def test_access_token_para_de_valer_quando_a_sessao_e_revogada(
    client, usuario, db
):
    login = _login(client, usuario)
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}

    assert client.get("/auth/me", headers=cabecalho).status_code == 200

    sessao = _sessao_do_refresh(db, login["refresh_token"])
    client.delete(f"/auth/sessoes/{sessao.id}", headers=cabecalho)

    assert client.get("/auth/me", headers=cabecalho).status_code == 401


def test_access_token_para_de_valer_quando_a_sessao_expira(
    client, usuario, db
):
    login = _login(client, usuario)
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}

    sessao = _sessao_do_refresh(db, login["refresh_token"])
    sessao.expira_em = datetime.utcnow() - timedelta(days=1)
    db.commit()

    assert client.get("/auth/me", headers=cabecalho).status_code == 401


def test_access_token_renovado_tambem_morre_com_a_sessao(
    client, usuario, db
):
    login = _login(client, usuario)
    novo = client.post(
        "/auth/refresh", json={"refresh_token": login["refresh_token"]}
    ).json()["access_token"]
    cabecalho = {"Authorization": f"Bearer {novo}"}

    assert client.get("/auth/me", headers=cabecalho).status_code == 200

    sessao = _sessao_do_refresh(db, login["refresh_token"])
    sessao.revogado = True
    db.commit()

    assert client.get("/auth/me", headers=cabecalho).status_code == 401


def test_access_token_antigo_sem_sid_continua_valendo(client, usuario):
    # tokens emitidos antes desta correcao nao tem "sid": nao podem ser
    # derrubados na hora da atualizacao (o caixa nao pode ser deslogado
    # no meio do turno) -- valem ate expirar, como sempre valeram.
    from app.auth.jwt import criar_token

    antigo = criar_token({"sub": usuario.email, "id": usuario.id})

    resposta = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {antigo}"}
    )

    assert resposta.status_code == 200


def test_access_token_com_sid_de_outro_usuario_e_recusado(
    client, usuario, usuario_comum, db
):
    # sessao pertence ao usuario_comum, mas o token diz que e' do
    # usuario (admin): nao pode valer
    from app.auth.jwt import criar_token

    sessao_alheia = RefreshToken(
        usuario_id=usuario_comum.id,
        token="token-sessao-alheia",
        expira_em=datetime.utcnow() + timedelta(days=90),
    )
    db.add(sessao_alheia)
    db.commit()
    db.refresh(sessao_alheia)

    forjado = criar_token(
        {"sub": usuario.email, "id": usuario.id, "sid": sessao_alheia.id}
    )

    resposta = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {forjado}"}
    )

    assert resposta.status_code == 401
