import pytest

from app.models.loja import Loja
from app.models.produto import Produto
from app.services.fiscal_service import cnpj_valido
from app.services.nfe_service import parsear_nfe
from app.tests.test_importacao_nfe import _xml_produto_existente

CNPJ = "11.222.333/0001-81"
FISCAL = {"ncm": "6109.10.00", "cfop": "5102", "csosn": "102", "origem": "0"}


@pytest.fixture(autouse=True)
def _ligado(monkeypatch):
    monkeypatch.setenv("VERTEX_FISCAL", "1")


@pytest.fixture()
def loja_id(db):
    loja = Loja(nome="Loja Fiscal", ativa=True)
    db.add(loja)
    db.commit()
    return loja.id


@pytest.fixture()
def produtos(db):
    novos = [
        Produto(codigo=f"F{i}", nome=f"Camisa {i}", categoria=categoria,
                preco_custo=1, preco_venda=2, estoque=0, estoque_minimo=0,
                ativo=ativo)
        for i, (categoria, ativo) in enumerate(
            [("ROUPA", True), ("ROUPA", True), ("BEBIDA", True), ("ROUPA", False)]
        )
    ]
    db.add_all(novos)
    db.commit()
    return [p.id for p in novos]


def _preencher(client, auth_headers, **dados):
    return client.put("/fiscal/produtos", json=dados, headers=auth_headers)


@pytest.mark.parametrize("cnpj,ok", [
    ("11222333000181", True),
    ("12ABC34501DE35", True),  # exemplo oficial do CNPJ com letras
    ("11222333000180", False),
    ("12ABC34501DE34", False),
    ("00000000000000", False),
    ("1122233300018", False),
])
def test_cnpj_valido(cnpj, ok):
    assert cnpj_valido(cnpj) is ok


def test_desligado_bloqueia_e_a_tela_fica_sabendo(client, auth_headers, monkeypatch):
    assert client.get("/configuracoes/", headers=auth_headers).json()["fiscal_ligado"] is True

    monkeypatch.delenv("VERTEX_FISCAL")
    assert client.get("/configuracoes/", headers=auth_headers).json()["fiscal_ligado"] is False
    assert client.get("/fiscal/produtos", headers=auth_headers).status_code == 403


def test_so_administrador(client, auth_headers, usuario, db):
    usuario.admin = False
    db.commit()
    assert client.get("/fiscal/produtos", headers=auth_headers).status_code == 403
    assert _preencher(client, auth_headers, categoria="ROUPA", **FISCAL).status_code == 403
    assert client.get("/fiscal/produtos").status_code in (401, 403)


def test_loja_salva_incompleta_e_diz_o_que_falta(client, auth_headers, loja_id):
    url = f"/fiscal/lojas/{loja_id}"
    assert "CNPJ" in client.get(url, headers=auth_headers).json()["faltando"]

    r = client.put(url, json={"cnpj": CNPJ, "uf": "am", "regime": "SIMPLES"},
                   headers=auth_headers)
    assert r.status_code == 200
    assert (r.json()["cnpj"], r.json()["uf"]) == ("11222333000181", "AM")
    assert "CNPJ" not in r.json()["faltando"]
    assert "inscrição estadual" in r.json()["faltando"]

    # campo que nao foi enviado continua como estava
    r = client.put(url, json={
        "razao_social": "Loja LTDA", "inscricao_estadual": "04.123.456-7",
        "cep": "69000-000", "logradouro": "Rua A", "numero": "10",
        "bairro": "Centro", "municipio": "Manaus",
    }, headers=auth_headers)
    assert r.json()["faltando"] == []
    assert r.json()["cnpj"] == "11222333000181"


@pytest.mark.parametrize("dados", [
    {"cnpj": "11.222.333/0001-80"}, {"cep": "123"}, {"uf": "XX"},
    {"inscricao_estadual": "ISENTO"}, {"numero": "9" * 21},
])
def test_loja_recusa_dado_errado(client, auth_headers, loja_id, dados):
    r = client.put(f"/fiscal/lojas/{loja_id}", json=dados, headers=auth_headers)
    assert r.status_code == 400


def test_loja_que_nao_existe(client, auth_headers):
    assert client.get("/fiscal/lojas/999", headers=auth_headers).status_code == 400


def test_preenche_por_categoria_sem_tocar_no_resto(client, auth_headers, produtos, db):
    r = _preencher(client, auth_headers, categoria="ROUPA", **FISCAL)
    assert r.json() == {"alterados": 2}  # o inativo fica de fora

    db.expire_all()
    assert db.get(Produto, produtos[0]).ncm == "61091000"
    assert db.get(Produto, produtos[2]).ncm is None

    lista = client.get("/fiscal/produtos?pendentes=true", headers=auth_headers).json()
    assert (lista["total"], lista["pendentes"], lista["encontrados"]) == (3, 1, 1)
    assert lista["itens"][0]["faltando"] == ["NCM", "CFOP", "CSOSN", "origem"]


def test_so_vazios_respeita_o_que_ja_foi_conferido(client, auth_headers, produtos, db):
    _preencher(client, auth_headers, produto_ids=[produtos[0]], ncm="22021000")
    r = _preencher(client, auth_headers, categoria="ROUPA", so_vazios=True, ncm="61091000")
    assert r.json() == {"alterados": 1}
    db.expire_all()
    assert db.get(Produto, produtos[0]).ncm == "22021000"
    assert db.get(Produto, produtos[1]).ncm == "61091000"


def test_limpar_campo_e_cest_so_e_cobrado_com_substituicao(client, auth_headers, produtos):
    ids = [produtos[2]]
    _preencher(client, auth_headers, produto_ids=ids, **{**FISCAL, "csosn": "500"})
    item = client.get("/fiscal/produtos?busca=F2", headers=auth_headers).json()["itens"][0]
    assert item["faltando"] == ["CEST"]
    # a contagem do banco usa a mesma regra
    assert client.get("/fiscal/produtos?pendentes=true&busca=F2",
                      headers=auth_headers).json()["encontrados"] == 1

    _preencher(client, auth_headers, produto_ids=ids, cest="03.007.00")
    assert client.get("/fiscal/produtos?pendentes=true&busca=F2",
                      headers=auth_headers).json()["encontrados"] == 0

    _preencher(client, auth_headers, produto_ids=ids, ncm=None)
    item = client.get("/fiscal/produtos?busca=F2", headers=auth_headers).json()["itens"][0]
    assert item["faltando"] == ["NCM"]


@pytest.mark.parametrize("dados", [
    {**FISCAL},                                        # sem dizer quais: nunca "todos"
    {"produto_ids": [], **FISCAL},
    {"categoria": "", **FISCAL},
    {"produto_ids": [1], "categoria": "ROUPA", **FISCAL},
    {"categoria": "ROUPA"},
    {"categoria": "ROUPA", "ncm": "123"},
    {"categoria": "ROUPA", "cfop": "6102"},
    {"categoria": "ROUPA", "csosn": "999"},
    {"categoria": "ROUPA", "origem": "9"},
    {"categoria": "ROUPA", "cest": "12"},
])
def test_pedido_errado_nao_muda_nada(client, auth_headers, produtos, db, dados):
    assert _preencher(client, auth_headers, **dados).status_code == 400
    db.expire_all()
    assert db.query(Produto).filter(
        (Produto.ncm.isnot(None)) | (Produto.cfop.isnot(None))
    ).count() == 0


def test_editar_produto_pelo_cadastro_nao_apaga_o_ncm(client, auth_headers, produtos, db):
    _preencher(client, auth_headers, produto_ids=[produtos[0]], **FISCAL)
    r = client.put(f"/produtos/{produtos[0]}", json={"codigo": "F0", "nome": "Outro nome"},
                   headers=auth_headers)
    assert r.status_code == 200
    db.expire_all()
    assert db.get(Produto, produtos[0]).ncm == "61091000"


def test_xml_da_compra_traz_ncm_e_cest(client, auth_headers, fornecedor, produto):
    xml = _xml_produto_existente(produto.codigo, fornecedor.cnpj).replace(
        "<qCom>", "<NCM>61091000</NCM><CEST>2806400</CEST><qCom>"
    )
    assert parsear_nfe(xml).itens[0].ncm == "61091000"

    item = client.post("/fornecedores/importar-nfe", json={"xml_conteudo": xml},
                       headers=auth_headers).json()["itens"][0]
    assert (item["ncm"], item["cest"]) == ("61091000", "2806400")


def _importar(client, auth_headers, fornecedor, **item):
    return client.post("/compras/importar-nfe", headers=auth_headers, json={
        "fornecedor_id": fornecedor.id, "forma_pagamento": "DINHEIRO",
        "itens": [{"descricao": "Item", "quantidade": 1, "custo": "3.00",
                   "preco_venda": "5.00", **item}],
    })


def test_importar_compra_grava_ncm_no_novo_e_so_completa_o_existente(
    client, auth_headers, fornecedor, produto, db
):
    r = _importar(client, auth_headers, fornecedor, codigo="XNOVO", ncm="61091000")
    assert r.status_code == 200
    assert db.query(Produto).filter(Produto.codigo == "XNOVO").one().ncm == "61091000"

    existente = {"codigo": produto.codigo, "produto_id": produto.id}
    _importar(client, auth_headers, fornecedor, ncm="22021000", **existente)
    _importar(client, auth_headers, fornecedor, ncm="61091000", **existente)
    db.expire_all()
    assert db.get(Produto, produto.id).ncm == "22021000"


def test_ncm_estranho_na_nota_nao_impede_a_compra(client, auth_headers, fornecedor, db):
    r = _importar(client, auth_headers, fornecedor, codigo="XRUIM", ncm="00", cest="abc")
    assert r.status_code == 200
    assert db.query(Produto).filter(Produto.codigo == "XRUIM").one().ncm is None
