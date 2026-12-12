"""Relatorios > Caixa: cards de dinheiro que entrou no periodo."""
from unittest import mock

from telas.relatorios import Relatorios, caixa, estoque, financeiro, indicadores
from telas.relatorios import relatorios as nucleo
from services import caixa_service

# rodar_em_thread e' importado em cada aba do pacote telas.relatorios
_MODULOS_COM_THREAD = (nucleo, caixa, estoque, financeiro, indicadores)


def _sem_thread(monkeypatch):
    for modulo in _MODULOS_COM_THREAD:
        monkeypatch.setattr(modulo, "rodar_em_thread", lambda *a, **k: None)


DADOS = {
    "dinheiro": "140.00", "pix": "100.00", "cartao": "50.00", "outros": "0",
    "fiado_recebido": "100.00", "total": "290.00", "sangrias": "25.00", "vendas_prazo": "80.00",
    "contas_pagas": "70.00", "sobrou": "195.00",
    "contas_pagas_por_forma": {"TRANSFERENCIA": "20.00", "DINHEIRO": "50.00"},
}


def test_cards_mostram_o_que_entrou(_qapp, monkeypatch):
    _sem_thread(monkeypatch)
    tela = Relatorios()
    tela._ao_atualizar_entradas(DADOS)

    assert tela.card_entrou_total.lbl_valor.text() == "R$ 290,00"
    assert tela.card_entrou_dinheiro.lbl_valor.text() == "R$ 140,00"
    assert tela.card_entrou_fiado.lbl_valor.text() == "R$ 100,00"
    assert tela.card_contas_pagas.lbl_valor.text() == "R$ 70,00"
    assert "R$ 50,00 dinheiro · R$ 20,00 transferência" in tela.card_contas_pagas.lbl_variacao.text()
    assert tela.card_sangrias.lbl_valor.text() == "R$ 25,00"
    assert tela.card_sobrou.lbl_valor.text() == "R$ 195,00"
    assert "R$ 80,00" in tela.lbl_entradas_nota.text()


def test_sobrou_negativo_mostra_sinal(_qapp, monkeypatch):
    _sem_thread(monkeypatch)
    tela = Relatorios()
    tela._ao_atualizar_entradas({**DADOS, "sobrou": "-40.00"})
    assert tela.card_sobrou.lbl_valor.text() == "− R$ 40,00"


def test_service_monta_a_url_com_periodo_e_loja():
    from datetime import date
    resposta = mock.Mock(status_code=200, json=mock.Mock(return_value=DADOS))
    with mock.patch.object(caixa_service, "get", return_value=resposta) as get:
        caixa_service.entradas_caixa(date(2026, 10, 1), date(2026, 10, 11), 2)
    get.assert_called_once_with("/caixa/entradas?inicio=2026-10-01&fim=2026-10-11&loja_id=2")


def test_atualizar_entradas_passa_na_validacao_do_worker(_qapp, monkeypatch):
    """Sem mock do rodar_em_thread: ele recusa callback que nao seja
    metodo de QObject (foi o que deixou os cards em branco na loja)."""
    monkeypatch.setattr(caixa, "entradas_caixa", lambda *a: DADOS)
    tela = Relatorios.__new__(Relatorios)
    _sem_thread(monkeypatch)
    Relatorios.__init__(tela)
    monkeypatch.undo()
    monkeypatch.setattr(caixa, "entradas_caixa", lambda *a: DADOS)

    tela._atualizar_entradas()  # levantava TypeError


def test_comparativo_lojas_alinha_numeros_a_direita_inclusive_o_traco(_qapp, monkeypatch):
    from PySide6.QtCore import Qt
    _sem_thread(monkeypatch)
    tela = Relatorios()
    tela._ao_atualizar_comparativo_lojas_sucesso([
        {"loja_nome": "Matriz", "receita_total": 10, "lucro": 0, "custo_incompleto": True,
         "quantidade_vendas": 2, "ticket_medio": 5},
    ])
    t = tela.tabela_comparativo_lojas
    for coluna in range(1, 5):
        assert t.horizontalHeaderItem(coluna).textAlignment() & Qt.AlignRight
        assert t.item(0, coluna).textAlignment() & Qt.AlignRight


def test_variacao_gigante_vira_mais_de_500(_qapp):
    from design.widgets import CardKPI
    card = CardKPI("Faturamento", "dollar-sign")
    card.definir_variacao(525)
    assert ">500%" in card.lbl_variacao.text()
    card.definir_variacao(60)
    assert "60%" in card.lbl_variacao.text()
