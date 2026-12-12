"""Escritas em rotas que so' exigem login deixam rastro, sem bloquear."""

from app.models.log_auditoria import LogAuditoria


def _logs(db):
    db.expire_all()
    return db.query(LogAuditoria).filter(
        LogAuditoria.acao.like("escrita:%")
    ).all()


def test_escrita_de_usuario_comum_e_registrada(
    client, usuario_comum, auth_headers_comum, db
):
    r = client.post(
        "/categorias-despesa/", json={"nome": "Luz"},
        headers=auth_headers_comum,
    )
    assert r.status_code == 200  # nao bloqueou

    (log,) = _logs(db)
    assert log.usuario_id == usuario_comum.id
    assert log.acao == "escrita:POST"
    assert log.detalhes == "/categorias-despesa/"


def test_leitura_nao_vira_log(client, auth_headers_comum, db):
    assert client.get(
        "/categorias-despesa/", headers=auth_headers_comum
    ).status_code == 200
    assert _logs(db) == []


def test_falha_ao_gravar_log_nao_derruba_a_operacao(
    client, auth_headers_comum, monkeypatch
):
    def quebra(*a, **k):
        raise RuntimeError("log fora do ar")

    monkeypatch.setattr(
        "app.auth.dependencies.LogAuditoriaService.registrar", quebra
    )
    r = client.post(
        "/categorias-despesa/", json={"nome": "Agua"},
        headers=auth_headers_comum,
    )
    assert r.status_code == 200
