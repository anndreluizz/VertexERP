"""Cancelar/devolver quando o caixa aberto e' de outro usuario (a
vendedora abre o caixa, o dono cancela a venda)."""
from datetime import datetime, timedelta

import pytest

from app.models.caixa import Caixa
from app.models.user import User
from app.models.venda import Venda


def _vender(client, headers, produto):
    r = client.post(
        "/vendas/",
        json={
            "forma_pagamento": "DINHEIRO",
            "itens": [{"produto_id": produto.id, "quantidade": 2, "valor_unitario": "20.00"}],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def _abrir(db, usuario_id, loja_id, **extra):
    caixa = Caixa(saldo_inicial=100, saldo_final=100, status="ABERTO",
                  usuario_id=usuario_id, loja_id=loja_id, **extra)
    db.add(caixa)
    db.commit()
    return caixa


def _estornar(client, headers, venda, acao):
    if acao == "cancelar":
        return client.delete(f"/vendas/{venda['id']}", headers=headers)
    return client.post(
        f"/vendas/{venda['id']}/devolucoes",
        json={"itens": [{"item_venda_id": venda["itens"][0]["id"], "quantidade": 2}],
              "forma_reembolso": "DINHEIRO"},
        headers=headers,
    )


@pytest.fixture()
def venda_da_vendedora(client, auth_headers_comum, produto, usuario_comum, db):
    r = client.post("/caixa/abrir", json={"saldo_inicial": 100}, headers=auth_headers_comum)
    assert r.status_code == 200, r.text
    venda = _vender(client, auth_headers_comum, produto)
    return venda, db.get(Caixa, r.json()["id"])


@pytest.mark.parametrize("acao", ["cancelar", "devolver"])
def test_estorna_no_caixa_em_que_a_venda_entrou(
    client, auth_headers, venda_da_vendedora, db, acao
):
    venda, caixa = venda_da_vendedora
    outro = User(nome="Outra", email="outra@vertex.com", senha="x", ativo=True, admin=False)
    db.add(outro)
    db.commit()
    caixa_outra = _abrir(db, outro.id, caixa.loja_id)

    r = _estornar(client, auth_headers, venda, acao)

    assert r.status_code == 200, r.text
    db.expire_all()
    assert caixa.saldo_final == 100
    assert caixa_outra.saldo_final == 100


def _trocar_de_caixa(db, caixa, quantos, **extra):
    """Fecha o caixa da venda e abre `quantos` de outras pessoas."""
    caixa.status = "FECHADO"
    db.commit()
    novos = []
    for i in range(quantos):
        u = User(nome=f"Pessoa {i}", email=f"p{i}@vertex.com", senha="x", ativo=True, admin=False)
        db.add(u)
        db.commit()
        novos.append(_abrir(db, u.id, caixa.loja_id, **extra))
    return novos


def test_caixa_da_venda_fechado_usa_o_unico_aberto_da_loja(
    client, auth_headers, venda_da_vendedora, db
):
    venda, caixa = venda_da_vendedora
    (novo,) = _trocar_de_caixa(db, caixa, 1)

    r = _estornar(client, auth_headers, venda, "cancelar")

    assert r.status_code == 200, r.text
    db.expire_all()
    assert novo.saldo_final == 60


def test_varios_caixas_de_outros_nao_adivinha(client, auth_headers, venda_da_vendedora, db):
    venda, caixa = venda_da_vendedora
    _trocar_de_caixa(db, caixa, 2)

    r = _estornar(client, auth_headers, venda, "cancelar")

    assert r.status_code == 400
    assert "Pessoa 0, Pessoa 1" in r.json()["detail"]


def test_caixa_vencido_de_outro_pede_pra_fechar(client, auth_headers, venda_da_vendedora, db):
    venda, caixa = venda_da_vendedora
    _trocar_de_caixa(db, caixa, 1, data_abertura=datetime.now() - timedelta(hours=25))

    r = _estornar(client, auth_headers, venda, "cancelar")

    assert r.status_code == 400
    assert "24 horas" in r.json()["detail"]


def test_caixa_aberto_em_outra_loja_nao_serve(client, auth_headers, venda_da_vendedora, db):
    from app.models.loja import Loja

    venda, caixa = venda_da_vendedora
    matriz, filial = Loja(nome="Matriz Teste"), Loja(nome="Filial Teste")
    db.add_all([matriz, filial])
    db.commit()
    db.get(Venda, venda["id"]).loja_id = matriz.id
    caixa.status = "FECHADO"
    db.commit()
    dono = db.query(User).filter(User.admin.is_(True)).first()
    _abrir(db, dono.id, filial.id)

    r = _estornar(client, auth_headers, venda, "cancelar")

    assert r.status_code == 400
    assert "na loja dessa venda" in r.json()["detail"]
