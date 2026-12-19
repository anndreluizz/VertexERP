"""Navegação: barra de menu do topo."""
from design.navegacao import CHAVE_INICIO, PRINCIPAIS, BarraMenu
from telas.principal import ITENS_MENU, PERMISSAO_TELA


def _barra(pode=lambda c: True):
    return BarraMenu(ITENS_MENU, pode)


def test_toda_tela_principal_existe_no_menu():
    assert set(PRINCIPAIS) <= {c for c, _, _ in ITENS_MENU}
    assert CHAVE_INICIO == PRINCIPAIS[0]


def test_o_que_nao_cabe_na_barra_vai_pro_mais():
    barra = _barra()
    assert list(barra._chips) == list(PRINCIPAIS)
    assert set(barra._extras) == {c for c, _, _ in ITENS_MENU} - set(PRINCIPAIS) - {"config"}  # a engrenagem do Header cobre


def test_vendedor_nao_ve_telas_de_admin():
    barra = _barra(lambda c: c not in PERMISSAO_TELA)
    assert not set(barra._chips) & set(PERMISSAO_TELA)
    assert not set(barra._extras) & set(PERMISSAO_TELA)
    assert {"dashboard", "pdv", "clientes", "produtos"} <= set(barra._chips)
    assert "config" not in barra._extras


def test_clique_no_item_emite_a_tela():
    barra = _barra()
    escolhidas = []
    barra.escolhida.connect(escolhidas.append)
    barra._chips["clientes"].click()
    assert escolhidas == ["clientes"]


def test_selecionar_marca_so_a_tela_atual_e_o_mais_mostra_o_nome():
    barra = _barra()
    barra.selecionar("pdv")
    assert [c for c, chip in barra._chips.items() if chip.isChecked()] == ["pdv"]
    assert barra._chip_mais.text() == "Mais"

    barra.selecionar("fornecedores")      # nao esta na barra: o "Mais" assume o nome
    assert not any(chip.isChecked() for chip in barra._chips.values())
    assert barra._chip_mais.isChecked() and barra._chip_mais.text().startswith("F")  # pode vir encurtado conforme a fonte
    assert barra.atual == "fornecedores"
