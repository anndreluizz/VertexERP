"""Excluir de vez: apaga do banco o cadastro sem historico; com venda,
fiado, compra ou kit o banco recusa e nada muda."""

from app.models.cliente import Cliente
from app.models.cliente_observacao import ClienteObservacao
from app.models.estoque_loja import EstoqueLoja
from app.models.historico_preco import HistoricoPreco
from app.models.item_venda import ItemVenda
from app.models.kit_item import KitItem
from app.models.loja import Loja
from app.models.movimento_estoque import MovimentoEstoque
from app.models.movimento_fiado import MovimentoFiado
from app.models.produto import Produto
from app.models.produto_foto import ProdutoFoto
from app.models.venda import Venda


def _apagar(client, headers, rota):
    return client.delete(f"{rota}/definitivo", headers=headers)


def _venda(db, cliente_id=None, produto_id=None):
    venda = Venda(
        cliente_id=cliente_id, valor_total=20, desconto=0,
        forma_pagamento="DINHEIRO", status="CANCELADA",
    )
    db.add(venda)
    db.commit()
    if produto_id:
        db.add(ItemVenda(
            venda_id=venda.id, produto_id=produto_id,
            quantidade=1, valor_unitario=20, subtotal=20,
        ))
        db.commit()
    return venda


def test_cliente_sem_historico_sai_do_banco(client, db, cliente, usuario, auth_headers):
    id_ = cliente.id
    db.add(ClienteObservacao(cliente_id=id_, usuario_id=usuario.id, texto="oi"))
    db.commit()

    assert _apagar(client, auth_headers, f"/clientes/{id_}").status_code == 200
    db.expire_all()
    assert db.query(Cliente).count() == 0
    assert db.query(ClienteObservacao).count() == 0
    assert _apagar(client, auth_headers, f"/clientes/{id_}").status_code == 400


def test_cliente_com_venda_nao_sai_nem_perde_o_vinculo(client, db, cliente, usuario, auth_headers):
    venda = _venda(db, cliente_id=cliente.id)
    db.add(ClienteObservacao(cliente_id=cliente.id, usuario_id=usuario.id, texto="oi"))
    db.commit()

    resposta = _apagar(client, auth_headers, f"/clientes/{cliente.id}")

    assert resposta.status_code == 400
    assert "inativar" in resposta.json()["detail"]
    db.refresh(venda)
    assert venda.cliente_id == cliente.id
    assert db.query(ClienteObservacao).count() == 1


def test_cliente_com_fiado_nao_sai(client, db, cliente, usuario, auth_headers):
    db.add(MovimentoFiado(cliente_id=cliente.id, usuario_id=usuario.id, tipo="COMPRA", valor=10))
    db.commit()

    assert _apagar(client, auth_headers, f"/clientes/{cliente.id}").status_code == 400


def test_produto_sem_uso_sai_com_o_que_e_so_dele(client, db, produto, usuario, auth_headers):
    loja = Loja(nome="Matriz")
    db.add(loja)
    db.commit()
    db.add_all([
        EstoqueLoja(produto_id=produto.id, loja_id=loja.id, quantidade=5),
        ProdutoFoto(produto_id=produto.id, imagem=b"x"),
        HistoricoPreco(
            produto_id=produto.id, usuario_id=usuario.id, preco_custo_anterior=1,
            preco_custo_novo=1, preco_venda_anterior=1, preco_venda_novo=2,
        ),
        MovimentoEstoque(produto_id=produto.id, usuario_id=usuario.id, tipo="ENTRADA", quantidade=5),
    ])
    db.commit()

    assert _apagar(client, auth_headers, f"/produtos/{produto.id}").status_code == 200
    db.expire_all()
    for modelo in (Produto, EstoqueLoja, ProdutoFoto, HistoricoPreco, MovimentoEstoque):
        assert db.query(modelo).count() == 0
    assert _apagar(client, auth_headers, "/produtos/9999").status_code == 404


def test_produto_vendido_ou_em_kit_nao_sai(client, db, produto, auth_headers):
    kit = Produto(codigo="K1", nome="Kit", preco_custo=0, preco_venda=1, estoque=0, estoque_minimo=0, eh_kit=True)
    vendido = Produto(codigo="V1", nome="Vendido", preco_custo=0, preco_venda=1, estoque=0, estoque_minimo=0)
    db.add_all([kit, vendido])
    db.commit()
    db.add(KitItem(kit_id=kit.id, produto_componente_id=produto.id, quantidade=1))
    db.add(ProdutoFoto(produto_id=vendido.id, imagem=b"x"))
    db.commit()
    _venda(db, produto_id=vendido.id)

    for p in (produto, vendido):
        resposta = _apagar(client, auth_headers, f"/produtos/{p.id}")
        assert resposta.status_code == 400
        assert "inativar" in resposta.json()["detail"]
    assert db.query(ProdutoFoto).count() == 1  # recusou: a foto fica

    # o kit pode sair; os componentes continuam
    assert _apagar(client, auth_headers, f"/produtos/{kit.id}").status_code == 200
    assert _apagar(client, auth_headers, f"/produtos/{produto.id}").status_code == 200


def test_vendedor_nao_exclui_de_vez(client, db, cliente, produto, auth_headers_comum):
    assert _apagar(client, auth_headers_comum, f"/clientes/{cliente.id}").status_code == 403
    assert _apagar(client, auth_headers_comum, f"/produtos/{produto.id}").status_code == 403
    assert db.query(Cliente).count() == 1 and db.query(Produto).count() == 1
