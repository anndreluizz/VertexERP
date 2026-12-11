def test_buscar_produto_por_codigo(client, auth_headers, produto):
    response = client.get(
        f"/pdv/produto/{produto.codigo}", headers=auth_headers
    )

    assert response.status_code == 200

    dados = response.json()

    assert dados["id"] == produto.id
    assert dados["nome"] == produto.nome


def test_buscar_produto_por_codigo_de_barras(client, auth_headers, db):
    from app.models.produto import Produto

    novo = Produto(
        codigo="P200",
        codigo_barras="7891234567890",
        nome="Produto com Código de Barras",
        preco_custo=5.0,
        preco_venda=9.9,
        estoque=20,
        estoque_minimo=2,
        ativo=True,
    )
    db.add(novo)
    db.commit()
    db.refresh(novo)

    response = client.get(
        f"/pdv/produto/{novo.codigo_barras}", headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json()["id"] == novo.id


def test_buscar_produto_inexistente(client, auth_headers):
    response = client.get("/pdv/produto/CODIGO-INEXISTENTE", headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["detail"] == "Produto não encontrado."


def test_pdv_usa_preco_promocional_vigente(client, auth_headers, produto, db):
    from datetime import date, timedelta

    produto.preco_promocional = 12.5
    produto.promocao_inicio = date.today() - timedelta(days=1)
    produto.promocao_fim = date.today() + timedelta(days=1)
    db.add(produto)
    db.commit()

    response = client.get(
        f"/pdv/produto/{produto.codigo}", headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json()["preco"] == 12.5


def test_pesquisa_varias_palavras_sem_acento_e_ordem(client, auth_headers, db):
    from app.models.produto import Produto

    for codigo, nome in [("P301", "Arroz Tio João 5kg"), ("P302", "Feijão Preto 1kg")]:
        db.add(Produto(
            codigo=codigo, nome=nome, preco_custo=1, preco_venda=2,
            estoque=5, estoque_minimo=1, ativo=True,
        ))
    db.commit()

    def nomes(q):
        r = client.get(f"/pdv/produtos?q={q}", headers=auth_headers)
        assert r.status_code == 200
        return [p["nome"] for p in r.json()]

    assert nomes("5kg arroz") == ["Arroz Tio João 5kg"]
    assert nomes("feijao") == ["Feijão Preto 1kg"]
    assert nomes("joao") == ["Arroz Tio João 5kg"]


def test_pesquisa_respeita_o_limite_pedido(client, auth_headers, db):
    from app.models.produto import Produto

    for i in range(35):
        db.add(Produto(
            codigo=f"L{i:03d}", nome=f"Limite item {i:02d}", preco_custo=1,
            preco_venda=2, estoque=5, estoque_minimo=1, ativo=True,
        ))
    db.commit()

    def qtd(extra=""):
        r = client.get(f"/pdv/produtos?q=limite{extra}", headers=auth_headers)
        assert r.status_code == 200
        return len(r.json())

    assert qtd() == 20                 # padrao de sempre
    assert qtd("&limite=31") == 31     # PDV pede 1 a mais pra saber se ha mais
    assert qtd("&limite=100") == 35
    assert client.get("/pdv/produtos?q=limite&limite=101", headers=auth_headers).status_code == 422


def test_pesquisa_comeco_de_palavra_estoque_e_erro_de_digitacao(client, auth_headers, db):
    from app.models.produto import Produto

    for codigo, nome, estoque in [
        ("Q401", "Banana Prata", 5),
        ("Q402", "Ana Maria Vestido", 0),
        ("Q403", "Vestido de Ana", 3),
        ("Q404", "Camiseta Basica", 2),
    ]:
        db.add(Produto(
            codigo=codigo, nome=nome, preco_custo=1, preco_venda=2,
            estoque=estoque, estoque_minimo=1, ativo=True,
        ))
    db.commit()

    def nomes(q):
        r = client.get(f"/pdv/produtos?q={q}", headers=auth_headers)
        assert r.status_code == 200
        return [p["nome"] for p in r.json()]

    # "ana" nao acha "Banana"; o zerado fica por ultimo
    assert nomes("ana") == ["Vestido de Ana", "Ana Maria Vestido"]
    # erro de digitacao corrigido so' quando nao ha resultado exato
    assert nomes("camizeta") == ["Camiseta Basica"]
    assert nomes("zzzxxx") == []
