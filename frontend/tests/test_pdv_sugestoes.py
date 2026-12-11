"""Sugestoes de produto ao digitar o nome no campo do codigo (sem F1)."""
from unittest import mock

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent

from tests.test_pdv import _tela_pdv

ACHADOS = [
    {"id": 1, "codigo": "0001", "nome": "Arroz Tio Joao 5kg", "preco": 25.0, "estoque": 4, "unidade": "UN"},
    {"id": 2, "codigo": "0002", "nome": "Arroz Branco 1kg", "preco": 6.0, "estoque": 9, "unidade": "UN"},
]


def _tecla(tela, tecla):
    evento = QKeyEvent(QEvent.KeyPress, tecla, Qt.NoModifier)
    return tela._tratar_tecla_sugestoes(evento)


def _digitar(tela, texto):
    """Digita e entrega a resposta da busca na hora (a busca real roda em
    thread; aqui o rodar_em_thread vira uma chamada direta)."""
    tela.campo_codigo.setText(texto)

    def direto(parent, func, *args, ao_sucesso=None, **_):
        ao_sucesso(func(*args))

    with mock.patch("telas.pdv.sugestoes.pesquisar_produtos", return_value=ACHADOS) as busca, \
            mock.patch("telas.pdv.sugestoes.rodar_em_thread", side_effect=direto):
        tela._atualizar_sugestoes()
    return busca


def test_nome_mostra_sugestoes_e_so_numero_nao():
    tela = _tela_pdv()
    _digitar(tela, "arroz")
    assert tela.lista_sugestoes.count() == 2
    assert not tela.lista_sugestoes.isHidden()

    busca = _digitar(tela, "7891234")  # codigo de barras: sem sugestao
    busca.assert_not_called()
    assert tela.lista_sugestoes.isHidden()


def test_setas_e_enter_adicionam_o_produto_com_a_quantidade_digitada():
    tela = _tela_pdv()
    _digitar(tela, "3*arroz")
    adicionados = []
    tela.adicionar_produto_ao_carrinho = lambda p, q: adicionados.append((p["id"], q)) or True

    assert _tecla(tela, Qt.Key_Return) is False  # sem navegar, Enter segue o fluxo normal
    assert _tecla(tela, Qt.Key_Down) and _tecla(tela, Qt.Key_Down)
    assert _tecla(tela, Qt.Key_Return)

    assert adicionados == [(2, 3)]
    assert tela.campo_codigo.text() == "" and tela.lista_sugestoes.isHidden()


def test_esc_fecha():
    tela = _tela_pdv()
    _digitar(tela, "arroz")
    assert _tecla(tela, Qt.Key_Escape)
    assert tela.lista_sugestoes.isHidden()


def test_f1_nao_existe_mais():
    tela = _tela_pdv()
    assert "busca" not in tela.atalhos
    assert not hasattr(tela, "atalho_f1") and not hasattr(tela, "bt_buscar")


def test_muitos_resultados_rolam_e_avisam_que_ha_mais():
    tela = _tela_pdv()
    muitos = [
        {"id": i, "codigo": f"{i:04d}", "nome": f"Arroz {i}", "preco": 5.0, "estoque": 3, "unidade": "UN"}
        for i in range(1, 32)  # 31 = pediu 1 a mais que o limite de 30
    ]
    tela.campo_codigo.setText("arroz")

    def direto(parent, func, *args, ao_sucesso=None, **_):
        ao_sucesso(func(*args))

    with mock.patch("telas.pdv.sugestoes.pesquisar_produtos", return_value=muitos) as busca, \
            mock.patch("telas.pdv.sugestoes.rodar_em_thread", side_effect=direto):
        tela._atualizar_sugestoes()
    assert busca.call_args.kwargs["limite"] == 31
    assert tela.lista_sugestoes.count() == 31  # 30 produtos + linha de aviso
    assert not (tela.lista_sugestoes.item(30).flags() & Qt.ItemIsSelectable)

    for _ in range(40):  # seta pra baixo nunca para na linha de aviso
        _tecla(tela, Qt.Key_Down)
    assert tela.lista_sugestoes.currentRow() == 29


def test_poucos_resultados_nao_mostram_aviso():
    tela = _tela_pdv()
    _digitar(tela, "arroz")
    assert tela.lista_sugestoes.count() == 2


def test_busca_roda_em_thread_e_resposta_velha_e_descartada():
    tela = _tela_pdv()
    tela.campo_codigo.setText("arroz")
    with mock.patch("telas.pdv.sugestoes.rodar_em_thread") as thread:
        tela._atualizar_sugestoes()
    thread.assert_called_once()  # nao chamou o servidor na thread da tela

    # a pessoa digitou mais enquanto a busca de "arroz" voltava
    tela.campo_codigo.setText("arroz branco")
    with mock.patch("telas.pdv.sugestoes.rodar_em_thread"):
        tela._atualizar_sugestoes()
    tela._ao_buscar_sugestoes(("arroz", ACHADOS))  # resposta velha
    assert tela.lista_sugestoes.count() == 0
    tela._ao_buscar_sugestoes(("arroz branco", ACHADOS))
    assert tela.lista_sugestoes.count() == 2
