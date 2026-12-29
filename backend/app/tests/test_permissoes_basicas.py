"""Acoes do dia a dia viraram permissao: sem perfil continua podendo
tudo; o perfil pode tirar uma a uma."""
import pytest

from app.auth.permissoes import PERMISSOES_BASICAS
from app.models.perfil import Perfil


def _perfil(db, usuario, permissoes):
    perfil = Perfil(nome="Teste", permissoes=list(permissoes))
    db.add(perfil)
    db.commit()
    usuario.perfil_id = perfil.id
    db.commit()


def _pedir(client, headers, chave, produto, cliente):
    venda = {
        "forma_pagamento": "DINHEIRO",
        "itens": [{"produto_id": produto.id, "quantidade": 1, "valor_unitario": "20.00"}],
    }
    fiado = {"cliente_id": cliente.id, "valor": 10}
    rotas = {
        "vendas.criar": [
            ("/vendas/", venda),
            ("/vendas/suspender", {"itens": venda["itens"]}),
            ("/fiado/movimentos", {**fiado, "tipo": "COMPRA", "registrar_venda": True}),
        ],
        "caixa.abrir": [("/caixa/abrir", {"saldo_inicial": 10})],
        "caixa.movimentar": [
            ("/movimentos-caixa/", {"tipo": "SANGRIA", "valor": 1, "descricao": "t"}),
        ],
        "fiado.receber": [
            ("/fiado/movimentos", {**fiado, "tipo": "PAGAMENTO", "forma_pagamento": "PIX"}),
        ],
        "clientes.cadastrar": [("/clientes/", {"nome": "Novo"})],
        "produtos.cadastrar": [("/produtos/", {"codigo": "N1", "nome": "Novo", "preco_venda": 5})],
    }
    return [client.post(r, json=c, headers=headers).status_code for r, c in rotas[chave]]


@pytest.mark.parametrize("chave", PERMISSOES_BASICAS)
def test_perfil_sem_a_permissao_e_barrado(
    client, db, usuario_comum, auth_headers_comum, produto, cliente, chave
):
    assert 403 not in _pedir(client, auth_headers_comum, chave, produto, cliente)

    _perfil(db, usuario_comum, [c for c in PERMISSOES_BASICAS if c != chave])
    assert set(_pedir(client, auth_headers_comum, chave, produto, cliente)) == {403}

    eu = client.get("/auth/me", headers=auth_headers_comum).json()
    assert eu["bloqueios"] == [chave]


def test_sem_perfil_e_admin_nao_tem_bloqueio(client, auth_headers, auth_headers_comum):
    for headers in (auth_headers, auth_headers_comum):
        assert client.get("/auth/me", headers=headers).json()["bloqueios"] == []


def test_migracao_devolve_o_dia_a_dia_aos_perfis_antigos(db):
    import importlib.util
    from pathlib import Path

    import sqlalchemy as sa

    arquivo = next(
        (Path(__file__).resolve().parents[2] / "migrations/versions").glob("c6e8a0b2d4f5_*.py")
    )
    spec = importlib.util.spec_from_file_location("migracao", arquivo)
    migracao = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migracao)
    assert set(migracao.BASICAS) == set(PERMISSOES_BASICAS)

    db.add(Perfil(nome="Antigo", permissoes=["caixa.fechar", "caixa.abrir"]))
    db.commit()

    class _Op:
        @staticmethod
        def execute(sql):
            db.execute(sa.text(sql))

    migracao.op = _Op
    migracao.upgrade()
    db.commit()
    db.expire_all()

    permissoes = db.query(Perfil).one().permissoes
    assert sorted(permissoes) == sorted({"caixa.fechar", *PERMISSOES_BASICAS})
