"""Clientes: ordenacao padrao por maior divida (o que importa pra cobrar)."""
from telas import clientes


def test_ordenacao_padrao_e_maior_saldo_devedor(_qapp, monkeypatch):
    monkeypatch.setattr(clientes.Clientes, "carregar", lambda self: None)
    tela = clientes.Clientes()
    assert tela.ordenacao == "MAIOR_SALDO"
    assert tela.combo_ordenacao.currentData() == "MAIOR_SALDO"
