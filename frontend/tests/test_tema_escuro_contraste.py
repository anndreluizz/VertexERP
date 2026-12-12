"""Tema escuro: texto com AA (4,5:1) e cartao visivel contra o fundo (borda >= 1,5:1)."""
import pytest

from design import tokens


def _lum(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contraste(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.fixture()
def escuro():
    tokens.aplicar(escuro=True)
    yield
    tokens.aplicar(escuro=False)


@pytest.mark.parametrize("texto,fundo", [
    ("TEXTO", "CARD"), ("TEXTO_SECUNDARIO", "CARD"), ("TEXTO_TERCIARIO", "CARD"),
    ("TEXTO_TERCIARIO", "FUNDO"), ("PRIMARIA", "CARD"), ("ERRO", "CARD"),
])
def test_texto_passa_aa(escuro, texto, fundo):
    assert _contraste(getattr(tokens, texto), getattr(tokens, fundo)) >= 4.5


def test_borda_do_cartao_aparece_no_escuro(escuro):
    assert _contraste(tokens.BORDA, tokens.CARD) >= 1.5
    assert _contraste(tokens.BORDA_CAMPO, tokens.CARD) >= 3.0
