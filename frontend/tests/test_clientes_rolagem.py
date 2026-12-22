"""A lista de clientes carrega mais linhas conforme a pessoa rola."""
from telas.clientes import MAX_LINHAS, Clientes


def test_rolar_ate_o_fim_mostra_todos(_qapp, monkeypatch):
    monkeypatch.setattr(Clientes, "carregar", lambda self: None)
    monkeypatch.setattr(Clientes, "_carregar_combo_lojas", lambda self: None)
    w = Clientes()
    w.clientes = [{"id": i, "nome": f"Cliente {i:03}"} for i in range(150)]
    w.filtrar_clientes()
    assert len(w._linhas) == MAX_LINHAS

    from PySide6.QtWidgets import QScrollArea
    barra = w.findChild(QScrollArea).verticalScrollBar()
    for _ in range(2):
        barra.setRange(0, 1000)
        barra.setValue(0)
        barra.setValue(1000)

    assert len(w._linhas) == 150
