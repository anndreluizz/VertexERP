"""Auditoria de autenticacao: login, falha, bloqueio, 2FA e logout.

O log registra QUEM/QUANDO/DE ONDE, nunca segredo nem dado pessoal:
e-mail de tentativa com usuario desconhecido NAO pode ir pro log.
"""

from app.models.log_auditoria import LogAuditoria

ENVIAR = "app.services.email_service.EmailService.enviar_email"


def _logs(db, acao=None):
    db.expire_all()
    consulta = db.query(LogAuditoria).order_by(LogAuditoria.id)
    if acao:
        consulta = consulta.filter(LogAuditoria.acao == acao)
    return consulta.all()


def _login(client, email, senha="senha123456"):
    return client.post("/auth/login", json={"email": email, "senha": senha})


def test_login_com_sucesso_e_registrado(client, usuario, db):
    assert _login(client, usuario.email).status_code == 200

    (log,) = _logs(db, "auth.login")
    assert log.usuario_id == usuario.id
    assert log.ip


def test_senha_errada_e_registrada_sem_a_senha(client, usuario, db):
    resposta = _login(client, usuario.email, "senha-errada-123")
    assert resposta.status_code == 401

    (log,) = _logs(db, "auth.login_falhou")
    assert log.usuario_id == usuario.id
    assert "senha-errada-123" not in (log.detalhes or "")


def test_email_desconhecido_e_registrado_sem_guardar_o_email(
    client, usuario, db
):
    resposta = _login(client, "ninguem.por.aqui@exemplo.com")
    assert resposta.status_code == 401

    (log,) = _logs(db, "auth.login_falhou")
    assert log.usuario_id is None
    assert "ninguem.por.aqui" not in (log.detalhes or "")


def test_bloqueio_por_excesso_de_tentativas_e_registrado(
    client, usuario, db
):
    for _ in range(5):
        _login(client, usuario.email, "senha-errada-123")

    resposta = _login(client, usuario.email, "senha-errada-123")
    assert resposta.status_code == 429

    assert len(_logs(db, "auth.login_bloqueado")) == 1


def test_login_com_2fa_so_registra_sucesso_depois_do_codigo(
    client, usuario, db, monkeypatch
):
    usuario.dois_fatores_ativo = True
    db.commit()
    corpos = []

    def _enviar(db_arg, destinatario, assunto, corpo, **kwargs):
        corpos.append(corpo)
        return True, None

    monkeypatch.setattr(ENVIAR, _enviar)

    primeiro = _login(client, usuario.email).json()
    assert _logs(db, "auth.login") == []

    codigo = next(t for t in corpos[0].split() if t.isdigit() and len(t) == 6)
    client.post(
        "/auth/verificar-2fa",
        json={
            "verificacao_id": primeiro["verificacao_id"],
            "codigo": codigo,
        },
    )

    (log,) = _logs(db, "auth.login")
    assert log.usuario_id == usuario.id


def test_codigo_2fa_errado_e_registrado(client, usuario, db, monkeypatch):
    usuario.dois_fatores_ativo = True
    db.commit()
    monkeypatch.setattr(ENVIAR, lambda *a, **k: (True, None))

    primeiro = _login(client, usuario.email).json()
    resposta = client.post(
        "/auth/verificar-2fa",
        json={
            "verificacao_id": primeiro["verificacao_id"],
            "codigo": "000000",
        },
    )

    assert resposta.status_code == 401
    assert len(_logs(db, "auth.2fa_falhou")) == 1
    assert "000000" not in "".join(l.detalhes or "" for l in _logs(db))


# ---- logout ----------------------------------------------------------


def test_logout_encerra_a_sessao_e_o_token_para_de_valer(
    client, usuario, db
):
    login = _login(client, usuario.email).json()
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get("/auth/me", headers=cabecalho).status_code == 200

    resposta = client.post("/auth/logout", headers=cabecalho)

    assert resposta.status_code == 200
    assert client.get("/auth/me", headers=cabecalho).status_code == 401
    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": login["refresh_token"]}
        ).status_code
        == 401
    )

    (log,) = _logs(db, "auth.logout")
    assert log.usuario_id == usuario.id


def test_logout_sem_login_e_recusado(client):
    assert client.post("/auth/logout").status_code in (401, 403)


def test_logout_de_token_antigo_sem_sid_nao_quebra(client, usuario, db):
    from app.auth.jwt import criar_token

    antigo = criar_token({"sub": usuario.email, "id": usuario.id})

    resposta = client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {antigo}"}
    )

    assert resposta.status_code == 200
    assert len(_logs(db, "auth.logout")) == 1
