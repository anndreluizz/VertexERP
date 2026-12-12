"""Opcao 'mascarar_dados_clientes': CPF/telefone/e-mail so' completos pra
quem tem a permissao (admin sempre tem). Desligada por padrao."""

from app.models.cliente import Cliente
from app.models.configuracao import Configuracao
from app.services.configuracao_service import ConfiguracaoService


def _cliente(db, loja_id=None):
    c = Cliente(nome="Maria", cpf_cnpj="12345678901",
                telefone="92991234567", email="maria@exemplo.com",
                loja_id=loja_id)
    db.add(c)
    db.commit()
    return c


def _ligar(db):
    ConfiguracaoService.buscar(db).mascarar_dados_clientes = True
    db.commit()


def test_desligado_por_padrao_mostra_tudo(client, db, auth_headers_comum):
    c = _cliente(db)
    r = client.get(f"/clientes/{c.id}", headers=auth_headers_comum)
    assert r.json()["cpf_cnpj"] == "12345678901"


def test_ligado_mascara_pra_comum_em_get_e_lista(client, db, auth_headers_comum):
    c = _cliente(db)
    _ligar(db)
    um = client.get(f"/clientes/{c.id}", headers=auth_headers_comum).json()
    assert um["cpf_cnpj"] == "***01"
    assert um["telefone"] == "***67"
    assert um["email"] == "m***@exemplo.com"
    lista = client.get("/clientes/", headers=auth_headers_comum).json()
    assert all("12345678901" not in str(x) for x in lista)


def test_admin_ve_completo(client, db, auth_headers):
    c = _cliente(db)
    _ligar(db)
    assert client.get(f"/clientes/{c.id}", headers=auth_headers).json()["cpf_cnpj"] == "12345678901"


def test_editar_com_valor_mascarado_nao_corrompe(client, db, auth_headers_comum):
    c = _cliente(db)
    _ligar(db)
    r = client.put(f"/clientes/{c.id}", headers=auth_headers_comum, json={
        "nome": "Maria S", "cpf_cnpj": "***01", "telefone": "***67",
        "email": "m***@exemplo.com", "ativo": True})
    assert r.status_code == 200, r.text
    db.expire_all()
    c = db.get(Cliente, c.id)
    assert (c.nome, c.cpf_cnpj, c.telefone, c.email) == (
        "Maria S", "12345678901", "92991234567", "maria@exemplo.com")
