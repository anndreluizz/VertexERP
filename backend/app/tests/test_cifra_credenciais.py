"""Auditoria 11/12, item 6: senha do e-mail e token do WhatsApp cifrados no banco."""
from sqlalchemy import text

from app.core import cifra
from app.models.configuracao import Configuracao


def test_cifrar_ida_e_volta(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "chave-de-teste")
    c = cifra.cifrar("minha-senha")
    assert c.startswith(cifra.PREFIXO) and "minha-senha" not in c
    assert cifra.decifrar(c) == "minha-senha"
    assert cifra.cifrar(c) == c  # nao cifra duas vezes


def test_texto_puro_antigo_continua_legivel_e_vazio_passa(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "chave-de-teste")
    assert cifra.decifrar("senha-antiga") == "senha-antiga"
    assert cifra.cifrar(None) is None and cifra.cifrar("") == ""


def test_chave_diferente_le_como_vazio_sem_quebrar(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "chave-A")
    c = cifra.cifrar("segredo")
    monkeypatch.setenv("SECRET_KEY", "chave-B")
    assert cifra.decifrar(c) is None


def test_sem_secret_key_nao_cifra(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    assert cifra.cifrar("segredo") == "segredo"


def test_no_banco_fica_cifrado_e_o_codigo_le_em_claro(db, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "chave-de-teste")  # no CI nao ha .env
    cfg = Configuracao(nome_loja="Loja", smtp_senha="senha-smtp-123", whatsapp_token="tok-wpp-456")
    db.add(cfg)
    db.commit()

    bruto = db.execute(
        text("SELECT smtp_senha, whatsapp_token FROM configuracoes WHERE id=:i"), {"i": cfg.id}
    ).one()
    assert "senha-smtp-123" not in bruto[0] and bruto[0].startswith(cifra.PREFIXO)
    assert "tok-wpp-456" not in bruto[1]

    db.expire_all()
    lido = db.get(Configuracao, cfg.id)
    assert lido.smtp_senha == "senha-smtp-123" and lido.whatsapp_token == "tok-wpp-456"
