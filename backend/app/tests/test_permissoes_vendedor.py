"""O que o Vendedor (usuario comum, sem perfil) nao pode fazer nem
chamando a API direto: desconto acima de 10%, ver o caixa dos outros,
desativar cliente sem aprovacao e lancar divida sem venda."""

import pytest

from app.auth.permissoes import PERMISSOES_BASICAS
from app.models.caixa import Caixa
from app.models.loja import Loja
from app.models.movimento_caixa import MovimentoCaixa
from app.models.perfil import Perfil


def _dar(db, usuario, *permissoes):
    # como todo perfil que ja existia (ver migracao c6e8a0b2d4f5)
    perfil = Perfil(nome="Perfil", permissoes=[*PERMISSOES_BASICAS, *permissoes])
    db.add(perfil)
    db.commit()
    usuario.perfil_id = perfil.id
    db.commit()


def _caixa(db, usuario, loja_id=None, valor=None):
    caixa = Caixa(
        saldo_inicial=0, saldo_final=0, status="ABERTO",
        usuario_id=usuario.id, loja_id=loja_id,
    )
    db.add(caixa)
    db.commit()
    if valor:
        db.add(MovimentoCaixa(
            caixa_id=caixa.id, usuario_id=usuario.id, tipo="VENDA",
            valor=valor, forma_pagamento="PIX", descricao="Venda",
        ))
        db.commit()
    return caixa


def _vender(client, headers, produto, desconto):
    return client.post("/vendas/", headers=headers, json={
        "forma_pagamento": "DINHEIRO", "desconto": desconto,
        "itens": [{"produto_id": produto.id, "quantidade": 1, "valor_unitario": "20.00"}],
    })


# ---------- desconto ----------

@pytest.mark.parametrize("desconto, status", [
    ("0", 201), ("2.00", 201), ("-5.00", 201), ("2.01", 400), ("20.00", 400),
])
def test_vendedor_so_da_ate_10_por_cento(
    client, db, auth_headers_comum, usuario_comum, produto, desconto, status
):
    _caixa(db, usuario_comum)
    resposta = _vender(client, auth_headers_comum, produto, desconto)

    assert resposta.status_code == status, resposta.json()
    db.refresh(produto)
    assert produto.estoque == (49 if status == 201 else 50)
    if status == 400:
        assert "10%" in resposta.json()["detail"]


def test_com_permissao_de_preco_da_desconto_maior(
    client, db, auth_headers_comum, usuario_comum, produto
):
    _caixa(db, usuario_comum)
    _dar(db, usuario_comum, "vendas.alterar_preco")
    assert _vender(client, auth_headers_comum, produto, "15.00").status_code == 201


# ---------- movimentos do caixa ----------

def _valores(client, headers, rota):
    resposta = client.get(rota, headers=headers)
    assert resposta.status_code == 200
    return sorted(float(m["valor"]) for m in resposta.json())


def test_vendedor_ve_so_os_movimentos_do_proprio_caixa(
    client, db, usuario, usuario_comum, auth_headers, auth_headers_comum
):
    outro = _caixa(db, usuario, valor=100)
    meu = _caixa(db, usuario_comum, valor=30)

    for rota in ("/movimentos-caixa/", "/movimentos-caixa/tipo/VENDA"):
        assert _valores(client, auth_headers_comum, rota) == [30]
        assert _valores(client, auth_headers, rota) == [30, 100]

    assert _valores(client, auth_headers_comum, f"/movimentos-caixa/caixa/{meu.id}") == [30]
    assert _valores(client, auth_headers_comum, f"/movimentos-caixa/caixa/{outro.id}") == []
    assert _valores(client, auth_headers, f"/movimentos-caixa/caixa/{outro.id}") == [100]


def test_gerente_de_uma_loja_nao_ve_o_caixa_da_outra(
    client, db, usuario, usuario_comum, auth_headers_comum
):
    matriz, filial = Loja(nome="Matriz"), Loja(nome="Filial")
    db.add_all([matriz, filial])
    db.commit()
    usuario_comum.loja_id = filial.id
    _dar(db, usuario_comum, "financeiro.ver")
    da_matriz = _caixa(db, usuario, matriz.id, 100)
    da_filial = _caixa(db, usuario, filial.id, 30)

    assert _valores(client, auth_headers_comum, "/movimentos-caixa/tipo/VENDA") == [30]
    assert _valores(client, auth_headers_comum, f"/movimentos-caixa/caixa/{da_matriz.id}") == []
    assert _valores(client, auth_headers_comum, f"/movimentos-caixa/caixa/{da_filial.id}") == [30]


# ---------- cadastro de cliente ----------

def _editar(client, headers, cliente, **mudanca):
    return client.put(
        f"/clientes/{cliente.id}", headers=headers,
        json={"nome": cliente.nome, "ativo": True, **mudanca},
    )


def test_vendedor_nao_desativa_cliente_pela_edicao(
    client, db, cliente, auth_headers, auth_headers_comum
):
    assert _editar(client, auth_headers_comum, cliente, ativo=False).status_code == 403
    db.refresh(cliente)
    assert cliente.ativo is True

    assert _editar(client, auth_headers, cliente, ativo=False).status_code == 200


def test_limite_de_credito_so_com_permissao(
    client, db, cliente, usuario_comum, auth_headers_comum
):
    cliente.limite_credito = 200
    db.commit()

    assert _editar(client, auth_headers_comum, cliente, limite_credito=99999).status_code == 403
    assert _editar(client, auth_headers_comum, cliente, limite_credito=None).status_code == 403
    # a tela devolve o cadastro inteiro: limite igual nao atrapalha a edicao
    igual = _editar(client, auth_headers_comum, cliente, limite_credito=200.0, cidade="MANAUS")
    assert igual.status_code == 200 and igual.json()["cidade"] == "MANAUS"

    _dar(db, usuario_comum, "clientes.limite_credito")
    assert _editar(client, auth_headers_comum, cliente, limite_credito=500).status_code == 200


# ---------- fiado ----------

def test_divida_sem_venda_exige_corrigir_fiado(
    client, db, cliente, usuario_comum, auth_headers, auth_headers_comum
):
    corpo = {"cliente_id": cliente.id, "tipo": "COMPRA", "valor": 50}

    def lancar(headers, **extra):
        return client.post("/fiado/movimentos", json={**corpo, **extra}, headers=headers)

    venda = lancar(auth_headers_comum, registrar_venda=True)  # compra fiada: liberada
    assert venda.status_code == 200
    assert lancar(auth_headers_comum).status_code == 403
    # venda_id de outra venda nao serve de desculpa
    assert lancar(
        auth_headers_comum, registrar_venda=True, venda_id=venda.json()["venda_id"]
    ).status_code == 403
    assert client.post(
        "/fiado/compra", json={"cliente_id": cliente.id, "valor": 50}, headers=auth_headers_comum
    ).status_code == 403

    _dar(db, usuario_comum, "fiado.corrigir")
    assert lancar(auth_headers_comum).status_code == 200
