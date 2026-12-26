"""Nota fiscal: seção de Configurações e preenchimento dos produtos."""
from unittest import mock

import pytest

import telas.configuracoes.fiscal as fiscal
import telas.importar_nfe as importar_nfe
import telas.produtos_fiscais as produtos
from tests.test_configuracoes import _descarta_telas, _tela_configuracoes  # noqa: F401

LOJA = {"loja_id": 1, "cnpj": "11222333000181", "regime": "SIMPLES", "uf": "AM",
        "faltando": ["CEP"]}
LISTA = {"total": 5, "pendentes": 2, "encontrados": 2, "itens": [
    {"id": 7, "codigo": "0007", "nome": "Camisa", "categoria": "ROUPA", "ncm": None,
     "cest": None, "cfop": None, "csosn": None, "origem": None, "faltando": ["NCM", "CFOP"]},
    {"id": 8, "codigo": "0008", "nome": "Suco", "categoria": None, "ncm": "22021000",
     "cest": None, "cfop": "5102", "csosn": "102", "origem": None, "faltando": ["origem"]},
]}


@pytest.fixture()
def pedidos(monkeypatch):
    """Troca a thread por uma lista do que a tela mandou fazer."""
    feitos = []

    def falso(_parent, func, *args, **callbacks):
        for callback in callbacks.values():
            assert hasattr(callback, "__self__")  # regra do rodar_em_thread real
        feitos.append((func, args))

    monkeypatch.setattr(fiscal, "rodar_em_thread", falso)
    monkeypatch.setattr(produtos, "rodar_em_thread", falso)
    return feitos


@pytest.fixture()
def dialogo(_qapp, pedidos):
    tela = produtos.ProdutosFiscaisDialog()
    tela._ao_carregar_categorias([{"nome": "ROUPA"}])
    tela._ao_carregar((tela._pedido, LISTA))
    pedidos.clear()
    yield tela
    tela.deleteLater()


def test_menu_so_aparece_com_a_nota_fiscal_ligada():
    tela = _tela_configuracoes()
    with mock.patch("telas.configuracoes.configuracoes.usuario_e_admin", return_value=True):
        tela._ao_carregar_sucesso({})
        assert tela.bt_fiscal_menu.isHidden()
        tela._filtrar_menu("nota")  # a busca nao pode revelar
        assert tela.bt_fiscal_menu.isHidden()

        tela._ao_carregar_sucesso({"fiscal_ligado": True})
        assert not tela.bt_fiscal_menu.isHidden()

    with mock.patch("telas.configuracoes.configuracoes.usuario_e_admin", return_value=False):
        tela._ao_carregar_sucesso({"fiscal_ligado": True})
        assert tela.bt_fiscal_menu.isHidden()


def test_abrir_a_secao_carrega_do_servidor():
    tela = _tela_configuracoes()
    with mock.patch("telas.configuracoes.fiscal.PaginaFiscal.carregar") as carregar:
        tela._selecionar_aba(12)
    assert tela.paginas.currentWidget() is tela.pagina_fiscal
    assert tela.bt_fiscal_menu.isChecked()
    carregar.assert_called_once()


def test_empresa_mostra_o_que_falta_e_salva(_qapp, pedidos):
    pagina = fiscal.PaginaFiscal()
    with mock.patch.object(fiscal.preferencias_service, "carregar_loja_id", return_value=1):
        pagina._ao_carregar(([{"id": 2, "nome": "Filial"}, {"id": 1, "nome": "Matriz"}], LISTA))
    assert pagina.combo_loja.currentData() == 1
    assert pagina.lbl_produtos.text() == "2 de 5 produtos sem todos os dados fiscais"
    assert not pagina.bt_salvar.isEnabled()  # ainda esperando os dados da loja

    pagina._mostrar_loja({**LOJA, "loja_id": 2, "uf": "SP"})  # resposta atrasada de outra loja
    assert not pagina.bt_salvar.isEnabled() and pagina.campos["uf"].text() == ""

    pagina._mostrar_loja(LOJA)
    assert pagina.campos["cnpj"].text() == "11.222.333/0001-81"
    assert "CEP" in pagina.lbl_faltando.text()

    pedidos.clear()
    pagina.campos["cep"].setText("69000-000")
    pagina._salvar()
    (func, (loja_id, dados)), = pedidos
    assert func is fiscal.salvar_loja_fiscal and loja_id == 1
    assert (dados["cep"], dados["regime"], dados["bairro"]) == ("69000-000", "SIMPLES", None)


def test_preenche_so_os_marcados_e_so_os_campos_digitados(dialogo, pedidos):
    assert not dialogo.bt_marcados.isEnabled() and not dialogo.bt_categoria.isEnabled()
    dialogo.tabela.selectRow(1)
    assert dialogo.bt_marcados.text() == "Preencher 1 marcado"

    dialogo.origem.setCurrentIndex(dialogo.origem.findData("0"))
    dialogo._preencher_marcados()
    assert pedidos == [(produtos.preencher_produtos_fiscais,
                        ({"produto_ids": [8], "origem": "0", "so_vazios": True},))]
    assert not dialogo.bt_marcados.isEnabled()  # sem clique duplo


def test_sem_nenhum_codigo_avisa_e_nao_envia(dialogo, pedidos):
    dialogo.tabela.selectRow(0)
    with mock.patch.object(produtos.QMessageBox, "warning") as aviso:
        dialogo._preencher_marcados()
    aviso.assert_called_once()
    assert pedidos == []


def test_categoria_inteira_pede_confirmacao(dialogo, pedidos):
    dialogo.categoria.setCurrentIndex(1)
    pedidos.clear()
    dialogo.ncm.setText("61091000")
    with mock.patch.object(produtos, "perguntar", return_value=produtos.QMessageBox.No):
        dialogo._preencher_categoria()
    assert pedidos == []
    with mock.patch.object(produtos, "perguntar", return_value=produtos.QMessageBox.Yes):
        dialogo._preencher_categoria()
    assert pedidos[0][1][0] == {"categoria": "ROUPA", "ncm": "61091000", "so_vazios": True}


def test_resposta_de_busca_antiga_e_ignorada(dialogo):
    dialogo.carregar()
    dialogo._ao_carregar((dialogo._pedido - 1, {**LISTA, "itens": []}))
    assert dialogo.tabela.rowCount() == 2


def test_importar_nota_repassa_o_ncm(_qapp, monkeypatch):
    enviados = []
    monkeypatch.setattr(importar_nfe, "rodar_em_thread",
                        lambda _p, func, *a, **_k: enviados.append((func, a)))
    monkeypatch.setattr(importar_nfe, "perguntar", lambda *a, **k: importar_nfe.QMessageBox.Yes)
    tela = importar_nfe.ImportarNFeDialog()
    tela._ao_preview_sucesso(mock.Mock(status_code=200, json=lambda: {
        "fornecedor": {"encontrado": True, "id": 3, "cnpj": "11222333000181",
                       "razao_social": "Fornecedor", "nome_fantasia": None, "margem_padrao": 50},
        "itens": [{"codigo": "A1", "descricao": "Camisa", "codigo_barras": None,
                   "ncm": "61091000", "cest": None, "quantidade": 2, "custo": 10,
                   "produto_id": None, "preco_atual": None, "preco_sugerido": 15}],
    }))
    tela._escolher_forma("DINHEIRO")
    enviados.clear()
    tela.confirmar()
    (func, (payload,)), = enviados
    assert func is importar_nfe.importar_nfe_confirmar
    assert payload["itens"][0]["ncm"] == "61091000"
