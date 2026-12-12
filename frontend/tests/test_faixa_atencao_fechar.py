"""Faixa amarela 'Atencao hoje': o x fecha, e so' volta se os avisos mudarem."""
from PySide6.QtWidgets import QPushButton

from design.lista import FaixaAtencao


def _fechar(faixa):
    next(b for b in faixa.findChildren(QPushButton) if b.toolTip() == "Fechar aviso").click()


def test_x_fecha_e_so_volta_quando_o_aviso_muda(_qapp):
    faixa = FaixaAtencao()
    avisos = [("320 sem estoque", "Ver lista", lambda: None)]
    faixa.definir(avisos)
    assert not faixa.isHidden()

    _fechar(faixa)
    assert faixa.isHidden()

    faixa.definir(avisos)                      # mesmo aviso: continua fechada
    assert faixa.isHidden()

    faixa.definir([("321 sem estoque", "Ver lista", lambda: None)])   # mudou: volta
    assert not faixa.isHidden()
