"""Um teste por falha achada na auditoria de 02/01/2027."""
from datetime import datetime
from decimal import Decimal

import pytest

from app.models.caixa import Caixa
from app.models.compra import Compra
from app.models.conta_pagar import ContaPagar
from app.models.estoque_loja import EstoqueLoja
from app.models.fornecedor import Fornecedor
from app.models.loja import Loja
from app.models.movimento_caixa import MovimentoCaixa
from app.models.movimento_fiado import MovimentoFiado
from app.models.produto import Produto
from app.models.transferencia_estoque import TransferenciaEstoque
from app.services.conta_pagar_service import ContaPagarService
from app.services.movimento_estoque_service import MovimentoEstoqueService

CHAVE = "3" * 44


def _loja(db, nome, produto=None, quantidade=0):
    loja = Loja(nome=nome)
    db.add(loja)
    db.commit()
    if produto is not None:
        db.add(EstoqueLoja(produto_id=produto.id, loja_id=loja.id, quantidade=quantidade))
        db.commit()
    return loja


def _estoque(db, produto, loja):
    db.expire_all()
    linha = db.query(EstoqueLoja).filter_by(produto_id=produto.id, loja_id=loja.id).first()
    return linha.quantidade if linha else 0


def _vender(client, headers, produto, **campos):
    r = client.post("/vendas/", headers=headers, json={
        "forma_pagamento": "DINHEIRO",
        "itens": [{"produto_id": produto.id, "quantidade": 1, "valor_unitario": "20.00"}],
        **campos,
    })
    assert r.status_code == 201, r.text
    return r.json()


def _nota(produto, **campos):
    return {
        "fornecedor_novo": {"razao_social": "Nova Ltda", "cnpj": "11122233000144"},
        "forma_pagamento": "BOLETO",
        "data_vencimento": "2027-02-01T00:00:00",
        "itens": [
            {"codigo": "NOVO1", "descricao": "Novo", "quantidade": 2, "custo": "3", "preco_venda": "5"},
            {"produto_id": produto.id, "codigo": produto.codigo, "descricao": "x",
             "quantidade": 2, "custo": "99", "preco_venda": "5"},
        ],
        **campos,
    }


def test_nota_com_erro_no_fim_nao_grava_nada_e_pode_repetir(
    client, auth_headers, produto, db, monkeypatch
):
    def cai(*a, **k):
        raise Exception("caiu no meio")

    with monkeypatch.context() as m:
        m.setattr(ContaPagarService, "criar_compra_prazo", staticmethod(cai))
        r = client.post("/compras/importar-nfe", json=_nota(produto), headers=auth_headers)
    assert r.status_code == 400

    db.expire_all()
    assert db.query(Compra).count() == 0
    assert db.query(Fornecedor).count() == 0
    assert db.query(Produto).count() == 1
    assert (produto.estoque, produto.preco_custo) == (50, 10)

    r = client.post("/compras/importar-nfe", json=_nota(produto), headers=auth_headers)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert produto.estoque == 52
    assert db.query(ContaPagar).count() == 1


def test_mesma_nota_nao_entra_duas_vezes(client, auth_headers, produto, db):
    nota = _nota(produto, chave_nfe=CHAVE)
    assert client.post("/compras/importar-nfe", json=nota, headers=auth_headers).status_code == 200
    r = client.post("/compras/importar-nfe", json=nota, headers=auth_headers)
    assert r.status_code == 400
    assert "já foi importada" in r.json()["detail"]
    assert db.query(Compra).count() == 1

    xml = f"""<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe{CHAVE}">
      <emit><CNPJ>11122233000144</CNPJ><xNome>Nova</xNome></emit>
      <det><prod><cProd>A</cProd><xProd>A</xProd><qCom>1</qCom><vUnCom>1</vUnCom></prod></det>
    </infNFe></NFe>"""
    previa = client.post(
        "/fornecedores/importar-nfe", json={"xml_conteudo": xml}, headers=auth_headers
    )
    assert previa.status_code == 400
    assert "já foi importada" in previa.json()["detail"]


def test_arquivo_que_nao_e_nota_explica_o_motivo(client, auth_headers):
    r = client.post(
        "/fornecedores/importar-nfe", json={"xml_conteudo": "<a/>"}, headers=auth_headers
    )
    assert r.status_code == 400
    assert "NF-e" in r.json()["detail"]


def test_transferencia_que_falha_na_entrada_desfaz_a_saida(
    client, auth_headers, produto, db, monkeypatch
):
    matriz, filial = _loja(db, "Matriz", produto, 10), _loja(db, "Filial")
    original = MovimentoEstoqueService.criar

    def falha_na_entrada(db_, dados, *a):
        if dados.tipo == "ENTRADA":
            raise Exception("caiu no meio")
        return original(db_, dados, *a)

    monkeypatch.setattr(MovimentoEstoqueService, "criar", staticmethod(falha_na_entrada))
    r = client.post(
        f"/estoque/transferencias?loja_id={matriz.id}", headers=auth_headers,
        json={"produto_id": produto.id, "loja_destino_id": filial.id, "quantidade": 4},
    )
    assert r.status_code == 400
    assert _estoque(db, produto, matriz) == 10
    assert db.query(TransferenciaEstoque).count() == 0


def test_transferencia_exige_permissao_e_quantidade_positiva(
    client, auth_headers, auth_headers_comum, produto, db
):
    matriz, filial = _loja(db, "Matriz", produto, 10), _loja(db, "Filial")
    url = f"/estoque/transferencias?loja_id={matriz.id}"
    dados = {"produto_id": produto.id, "loja_destino_id": filial.id, "quantidade": 1}
    assert client.post(url, json=dados, headers=auth_headers_comum).status_code == 403
    negativa = client.post(url, json={**dados, "quantidade": -5}, headers=auth_headers)
    assert negativa.status_code == 422
    assert _estoque(db, produto, matriz) == 10


@pytest.mark.parametrize("antes, depois, final", [(0, 3, 7), (2, 0, 10), (2, 3, 7)])
def test_contagem_respeita_vendas_antes_e_depois_de_contar(
    client, auth_headers, produto, db, antes, depois, final
):
    loja = _loja(db, "Matriz", produto, 12)

    def sai(quantidade):
        if quantidade:
            r = client.post(
                f"/estoque/movimentos?loja_id={loja.id}", headers=auth_headers,
                json={"produto_id": produto.id, "tipo": "SAIDA", "quantidade": quantidade},
            )
            assert r.status_code < 300, r.text

    contagem = client.post(
        f"/estoque/contagens?loja_id={loja.id}", json={}, headers=auth_headers
    ).json()
    base = f"/estoque/contagens/{contagem['id']}"
    sai(antes)
    client.put(
        f"{base}/itens/{contagem['itens'][0]['id']}",
        json={"quantidade_contada": 10}, headers=auth_headers,
    )
    sai(depois)
    assert client.post(f"{base}/finalizar", headers=auth_headers).status_code == 200
    assert _estoque(db, produto, loja) == final


def _pagar(client, headers, cliente, valor, forma="DINHEIRO", sufixo=""):
    return client.post(f"/fiado/movimentos{sufixo}", headers=headers, json={
        "cliente_id": cliente.id, "tipo": "PAGAMENTO", "valor": valor,
        "forma_pagamento": forma,
    })


def test_cancelar_fiado_ja_pago_recusa_e_nao_mexe_em_nada(
    client, auth_headers, produto, cliente, caixa_aberto, db
):
    venda = _vender(client, auth_headers, produto, forma_pagamento="PRAZO", cliente_id=cliente.id)
    assert _pagar(client, auth_headers, cliente, 12).status_code == 200

    r = client.delete(f"/vendas/{venda['id']}", headers=auth_headers)
    assert r.status_code == 400
    assert "já foi paga" in r.json()["detail"]
    db.expire_all()
    assert produto.estoque == 49


def test_cancelar_fiado_abate_sem_contar_como_pagamento(
    client, auth_headers, produto, cliente, caixa_aberto, db
):
    venda = _vender(client, auth_headers, produto, forma_pagamento="PRAZO", cliente_id=cliente.id)
    assert client.delete(f"/vendas/{venda['id']}", headers=auth_headers).status_code == 200
    assert [m.tipo for m in db.query(MovimentoFiado).order_by(MovimentoFiado.id)] == ["COMPRA", "HAVER"]
    assert client.get(f"/fiado/saldo/{cliente.id}", headers=auth_headers).json()["saldo"] == 0


def test_recebimento_cai_no_caixa_da_loja_certa(client, auth_headers, usuario, cliente, db):
    lojas = [_loja(db, "Matriz"), _loja(db, "Filial")]
    for loja in lojas:
        db.add(Caixa(saldo_inicial=0, saldo_final=0, status="ABERTO",
                     usuario_id=usuario.id, loja_id=loja.id))
    db.add(MovimentoFiado(cliente_id=cliente.id, usuario_id=usuario.id, tipo="COMPRA", valor=100))
    db.commit()

    for loja in lojas:
        r = _pagar(client, auth_headers, cliente, 10, sufixo=f"?loja_id={loja.id}")
        assert r.status_code == 200, r.text
        caixa = db.query(Caixa).filter_by(loja_id=loja.id).one()
        db.refresh(caixa)
        assert caixa.saldo_final == 10

    sem_loja = _pagar(client, auth_headers, cliente, 10)
    assert sem_loja.status_code == 400
    assert "mais de uma loja" in sem_loja.json()["detail"]


def test_corrigir_pagamento_nao_passa_da_divida(client, auth_headers, usuario, cliente, caixa_aberto, db):
    db.add(MovimentoFiado(cliente_id=cliente.id, usuario_id=usuario.id, tipo="COMPRA", valor=100))
    db.commit()
    mov = _pagar(client, auth_headers, cliente, 50).json()
    url = f"/fiado/movimentos/{mov['id']}"
    r = client.put(url, json={"valor": 500}, headers=auth_headers)
    assert r.status_code == 400
    assert "R$ 100,00" in r.json()["detail"]
    assert client.put(url, json={"valor": 100}, headers=auth_headers).status_code == 200

    assert client.delete(url, headers=auth_headers).status_code == 200
    assert client.delete(url, headers=auth_headers).status_code == 400
    assert sum(m.valor for m in db.query(MovimentoCaixa)) == 0


def test_lucro_desconta_o_desconto_e_guarda_o_custo_do_dia(
    client, auth_headers, produto, caixa_aberto, db
):
    hoje = datetime.now().date().isoformat()
    venda = _vender(client, auth_headers, produto, desconto="2.00", itens=[
        {"produto_id": produto.id, "quantidade": 2, "valor_unitario": "20.00"},
    ])
    produto.preco_custo = Decimal("15")
    db.commit()

    def lucros():
        url = f"?data_inicio={hoje}&data_fim={hoje}"
        geral = client.get(f"/relatorios/vendas{url}", headers=auth_headers)
        margem = client.get(f"/relatorios/margem-categoria{url}", headers=auth_headers)
        assert geral.status_code == margem.status_code == 200, geral.text + margem.text
        return geral.json()["lucro"]["atual"], margem.json()[0]["lucro"]

    # 40 - 2 de desconto - custo 20 (o do dia, nao os 30 de hoje)
    assert lucros() == (18, 18)
    detalhe = client.get(f"/vendas/{venda['id']}", headers=auth_headers).json()
    assert detalhe["lucro"] == 18

    r = client.post(f"/vendas/{venda['id']}/devolucoes", headers=auth_headers, json={
        "forma_reembolso": "DINHEIRO",
        "itens": [{"item_venda_id": detalhe["itens"][0]["id"], "quantidade": 1}],
    })
    assert r.status_code < 300, r.text
    assert lucros() == (9, 9)


def test_erro_do_banco_nao_aparece_na_tela(client, auth_headers, produto, caixa_aberto, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from app.repositories.item_venda_repository import ItemVendaRepository

    def cai(*a):
        raise OperationalError("SELECT segredo", {}, Exception("conexao"))

    monkeypatch.setattr(ItemVendaRepository, "criar", staticmethod(cai))
    r = client.post("/vendas/", headers=auth_headers, json={
        "forma_pagamento": "DINHEIRO",
        "itens": [{"produto_id": produto.id, "quantidade": 1, "valor_unitario": "20.00"}],
    })
    assert r.status_code == 500
    assert "SELECT" not in r.text
