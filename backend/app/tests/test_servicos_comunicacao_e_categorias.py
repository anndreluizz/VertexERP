"""Cobertura de e-mail, WhatsApp e categorias de despesa (auditoria 11/12:
estavam entre os menos testados)."""
from unittest import mock

from app.services.configuracao_service import ConfiguracaoService
from app.services.email_service import EmailService
from app.services.whatsapp_service import WhatsappService, _formatar_numero


def _config(db, **campos):
    cfg = ConfiguracaoService.buscar(db)
    for nome, valor in campos.items():
        setattr(cfg, nome, valor)
    db.commit()
    return cfg


# ---------------- e-mail ----------------

def test_email_desligado_ou_sem_config_ou_sem_destinatario(db):
    _config(db, smtp_ativo=False)
    ok, motivo = EmailService.enviar_email(db, "a@b.com", "assunto", "corpo")
    assert not ok and "desligada" in motivo

    _config(db, smtp_ativo=True, smtp_host=None)
    ok, motivo = EmailService.enviar_email(db, "a@b.com", "assunto", "corpo")
    assert not ok and "não configurado" in motivo

    _config(db, smtp_host="smtp.exemplo.com", smtp_usuario="loja@exemplo.com", smtp_senha="s3nh4-smtp")
    ok, motivo = EmailService.enviar_email(db, None, "assunto", "corpo")
    assert not ok and "sem e-mail" in motivo


def test_email_enviado_com_anexo_usa_login_e_remetente(db):
    _config(
        db, smtp_ativo=True, smtp_host="smtp.exemplo.com", smtp_usuario="loja@exemplo.com",
        smtp_senha="s3nh4-smtp", smtp_remetente="Loja <loja@exemplo.com>",
    )
    with mock.patch("app.services.email_service.smtplib.SMTP") as smtp:
        servidor = smtp.return_value.__enter__.return_value
        ok, motivo = EmailService.enviar_email(
            db, "cliente@x.com", "Comprovante", "Segue.", anexo_bytes=b"%PDF-1.4", anexo_nome="c.pdf"
        )

    assert ok and motivo is None
    servidor.starttls.assert_called_once()
    # a senha chega em claro no login mesmo guardada cifrada no banco
    servidor.login.assert_called_once_with("loja@exemplo.com", "s3nh4-smtp")
    remetente, destinatario, texto = servidor.sendmail.call_args.args
    assert remetente == "Loja <loja@exemplo.com>" and destinatario == "cliente@x.com"
    assert "c.pdf" in texto and "Comprovante" in texto


def test_email_falha_do_servidor_vira_motivo_sem_levantar(db):
    _config(db, smtp_ativo=True, smtp_host="h", smtp_usuario="u", smtp_senha="s")
    with mock.patch("app.services.email_service.smtplib.SMTP", side_effect=OSError("sem rede")):
        ok, motivo = EmailService.enviar_email(db, "a@b.com", "x", "y")
    assert not ok and "sem rede" in motivo


# ---------------- WhatsApp ----------------

def test_formatar_numero():
    assert _formatar_numero("(92) 99999-0000") == "5592999990000"
    assert _formatar_numero("5592999990000") == "5592999990000"
    assert _formatar_numero("sem numero") is None and _formatar_numero(None) is None


def test_whatsapp_mensagem_so_envia_ligado_e_configurado(db):
    with mock.patch("app.services.whatsapp_service.requests.post") as post:
        _config(db, whatsapp_ativo=False)
        assert WhatsappService.enviar_mensagem(db, "92999990000", "oi") is False

        _config(db, whatsapp_ativo=True, whatsapp_instance_id=None)
        assert WhatsappService.enviar_mensagem(db, "92999990000", "oi") is False

        _config(db, whatsapp_instance_id="inst1", whatsapp_token="tok-secreto")
        assert WhatsappService.enviar_mensagem(db, "sem numero", "oi") is False
        post.assert_not_called()

        post.return_value.status_code = 200
        assert WhatsappService.enviar_mensagem(db, "(92) 99999-0000", "oi") is True
        url = post.call_args.args[0]
        assert "inst1" in url and "tok-secreto" in url and url.endswith("/send-text")
        assert post.call_args.kwargs["json"]["phone"] == "5592999990000"

        post.return_value.status_code = 500
        assert WhatsappService.enviar_mensagem(db, "92999990000", "oi") is False

        post.side_effect = OSError("fora do ar")
        assert WhatsappService.enviar_mensagem(db, "92999990000", "oi") is False


def test_whatsapp_documento_devolve_o_motivo(db):
    with mock.patch("app.services.whatsapp_service.requests.post") as post:
        _config(db, whatsapp_ativo=False)
        ok, motivo = WhatsappService.enviar_documento(db, "92999990000", "QUJD")
        assert not ok and "desligada" in motivo

        _config(db, whatsapp_ativo=True, whatsapp_instance_id=None)
        ok, motivo = WhatsappService.enviar_documento(db, "92999990000", "QUJD")
        assert not ok and "não configurados" in motivo

        _config(db, whatsapp_instance_id="inst1", whatsapp_token="tok")
        ok, motivo = WhatsappService.enviar_documento(db, None, "QUJD")
        assert not ok and "sem telefone" in motivo

        post.return_value.status_code = 200
        ok, motivo = WhatsappService.enviar_documento(db, "92999990000", "QUJD", "c.pdf", "Segue")
        assert ok and motivo is None and post.call_args.args[0].endswith("/send-document/pdf")

        post.return_value.status_code = 400
        ok, motivo = WhatsappService.enviar_documento(db, "92999990000", "QUJD")
        assert not ok and "400" in motivo

        post.side_effect = OSError("timeout")
        ok, motivo = WhatsappService.enviar_documento(db, "92999990000", "QUJD")
        assert not ok and "timeout" in motivo


# ---------------- categorias de despesa ----------------

def test_categorias_de_despesa_crud_completo(client, auth_headers):
    r = client.post("/categorias-despesa/", json={"nome": "Aluguel"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    cat_id = r.json()["id"]

    dup = client.post("/categorias-despesa/", json={"nome": "Aluguel"}, headers=auth_headers)
    assert dup.status_code == 400 and "já cadastrada" in dup.json()["detail"]

    outra = client.post("/categorias-despesa/", json={"nome": "Energia"}, headers=auth_headers).json()
    assert [c["nome"] for c in client.get("/categorias-despesa/", headers=auth_headers).json()] \
        == sorted(["Aluguel", "Energia"])

    r = client.put(f"/categorias-despesa/{cat_id}", json={"nome": "Aluguel da loja"}, headers=auth_headers)
    assert r.status_code == 200 and r.json()["nome"] == "Aluguel da loja"

    r = client.put(f"/categorias-despesa/{cat_id}", json={"nome": "Energia"}, headers=auth_headers)
    assert r.status_code in (400, 404) and "Já existe" in r.json()["detail"]
    r = client.put("/categorias-despesa/99999", json={"nome": "X"}, headers=auth_headers)
    assert r.status_code in (400, 404) and "não encontrada" in r.json()["detail"]

    assert client.delete(f"/categorias-despesa/{outra['id']}", headers=auth_headers).status_code == 200
    r = client.delete(f"/categorias-despesa/{outra['id']}", headers=auth_headers)
    assert r.status_code in (400, 404) and "não encontrada" in r.json()["detail"]


def test_excluir_categoria_de_despesa_exige_permissao(client, auth_headers, auth_headers_comum):
    cat = client.post("/categorias-despesa/", json={"nome": "Frete"}, headers=auth_headers).json()
    r = client.delete(f"/categorias-despesa/{cat['id']}", headers=auth_headers_comum)
    assert r.status_code == 403
