"""Configuracao "exigir 2FA para administradores".

Desligada por padrao. So' liga se o e-mail estiver funcionando de
verdade (manda um e-mail de teste ao admin que esta ligando) -- senao
o 2FA por e-mail travaria o unico admin da loja fora do sistema.
"""

from app.services.configuracao_service import ConfiguracaoService

ENVIAR = "app.services.email_service.EmailService.enviar_email"


def _smtp_pronto(db):
    config = ConfiguracaoService.buscar(db)
    config.smtp_ativo = True
    config.smtp_host = "smtp.exemplo.com"
    config.smtp_usuario = "loja@exemplo.com"
    config.smtp_senha = "segredo-de-teste"
    db.commit()


def _exigir(db, valor=True):
    config = ConfiguracaoService.buscar(db)
    config.exigir_2fa_admin = valor
    db.commit()


def _login(client, usuario):
    return client.post(
        "/auth/login",
        json={"email": usuario.email, "senha": "senha123456"},
    )


# ---- ligar a configuracao ------------------------------------------


def test_padrao_e_desligado(client, auth_headers):
    resposta = client.get("/configuracoes/", headers=auth_headers)

    assert resposta.json()["exigir_2fa_admin"] is False


def test_nao_liga_sem_smtp_configurado(client, auth_headers, db):
    resposta = client.put(
        "/configuracoes/",
        json={"exigir_2fa_admin": True},
        headers=auth_headers,
    )

    assert resposta.status_code == 400
    assert "e-mail" in resposta.json()["detail"].lower()
    assert ConfiguracaoService.buscar(db).exigir_2fa_admin is False


def test_nao_liga_se_o_email_de_teste_falhar(
    client, auth_headers, db, monkeypatch
):
    _smtp_pronto(db)
    monkeypatch.setattr(
        ENVIAR, lambda *a, **k: (False, "servidor recusou a conexao")
    )

    resposta = client.put(
        "/configuracoes/",
        json={"exigir_2fa_admin": True},
        headers=auth_headers,
    )

    assert resposta.status_code == 400
    assert "servidor recusou a conexao" in resposta.json()["detail"]
    db.expire_all()
    assert ConfiguracaoService.buscar(db).exigir_2fa_admin is False


def test_liga_quando_o_email_de_teste_chega_ao_admin(
    client, auth_headers, usuario, db, monkeypatch
):
    _smtp_pronto(db)
    enviados = []

    def _enviar(db_arg, destinatario, assunto, corpo, **kwargs):
        enviados.append(destinatario)
        return True, None

    monkeypatch.setattr(ENVIAR, _enviar)

    resposta = client.put(
        "/configuracoes/",
        json={"exigir_2fa_admin": True},
        headers=auth_headers,
    )

    assert resposta.status_code == 200
    assert resposta.json()["exigir_2fa_admin"] is True
    assert enviados == [usuario.email]


def test_smtp_enviado_na_mesma_chamada_vale_para_a_checagem(
    client, auth_headers, db, monkeypatch
):
    monkeypatch.setattr(ENVIAR, lambda *a, **k: (True, None))

    resposta = client.put(
        "/configuracoes/",
        json={
            "smtp_ativo": True,
            "smtp_host": "smtp.exemplo.com",
            "smtp_usuario": "loja@exemplo.com",
            "smtp_senha": "segredo-de-teste",
            "exigir_2fa_admin": True,
        },
        headers=auth_headers,
    )

    assert resposta.status_code == 200
    assert resposta.json()["exigir_2fa_admin"] is True


def test_desligar_nao_exige_email_funcionando(client, auth_headers, db):
    _exigir(db, True)

    resposta = client.put(
        "/configuracoes/",
        json={"exigir_2fa_admin": False},
        headers=auth_headers,
    )

    assert resposta.status_code == 200
    assert resposta.json()["exigir_2fa_admin"] is False


def test_so_admin_muda_a_configuracao(client, auth_headers_comum):
    resposta = client.put(
        "/configuracoes/",
        json={"exigir_2fa_admin": True},
        headers=auth_headers_comum,
    )

    assert resposta.status_code == 403


# ---- efeito no login -----------------------------------------------


def test_admin_sem_2fa_proprio_passa_a_precisar_do_codigo(
    client, usuario, db, monkeypatch
):
    _exigir(db)
    enviados = []

    def _enviar(db_arg, destinatario, assunto, corpo, **kwargs):
        enviados.append(destinatario)
        return True, None

    monkeypatch.setattr(ENVIAR, _enviar)
    assert usuario.dois_fatores_ativo is False

    dados = _login(client, usuario).json()

    assert dados["requer_2fa"] is True
    assert "access_token" not in dados
    assert enviados == [usuario.email]


def test_usuario_comum_nao_e_afetado(client, usuario_comum, db, monkeypatch):
    _exigir(db)
    monkeypatch.setattr(ENVIAR, lambda *a, **k: (True, None))

    resposta = client.post(
        "/auth/login",
        json={"email": usuario_comum.email, "senha": "senha123456"},
    )

    assert resposta.status_code == 200
    assert "access_token" in resposta.json()
    assert "requer_2fa" not in resposta.json()


def test_com_a_configuracao_desligada_admin_entra_normal(
    client, usuario, db
):
    _exigir(db, False)

    dados = _login(client, usuario).json()

    assert "access_token" in dados


def test_falha_no_envio_nao_deixa_o_admin_passar(
    client, usuario, db, monkeypatch
):
    _exigir(db)
    monkeypatch.setattr(ENVIAR, lambda *a, **k: (False, "sem rede"))

    resposta = _login(client, usuario)

    assert resposta.status_code == 503
    assert "access_token" not in resposta.json()


def test_admin_completa_o_login_com_o_codigo(
    client, usuario, db, monkeypatch
):
    _exigir(db)
    corpos = []

    def _enviar(db_arg, destinatario, assunto, corpo, **kwargs):
        corpos.append(corpo)
        return True, None

    monkeypatch.setattr(ENVIAR, _enviar)

    primeiro = _login(client, usuario).json()
    codigo = next(
        t for t in corpos[0].split() if t.strip(".").isdigit()
        and len(t.strip(".")) == 6
    ).strip(".")

    segundo = client.post(
        "/auth/verificar-2fa",
        json={
            "verificacao_id": primeiro["verificacao_id"],
            "codigo": codigo,
        },
    )

    assert segundo.status_code == 200
    assert "access_token" in segundo.json()
