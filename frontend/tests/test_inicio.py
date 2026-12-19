"""Início do Vertex 2.0: numeros do dia, vendas por hora e mais vendidos."""
from datetime import date, datetime, timedelta

from telas.inicio import modo_destaque, resumo_inicio

HOJE = date(2026, 11, 5)  # quinta


def _venda(dia, hora, valor, itens=()):
    return {"status": "FINALIZADA", "valor_total": valor,
            "data": datetime.combine(dia, datetime.min.time()).replace(hour=hora).isoformat(),
            "itens": [{"produto_id": p, "quantidade": q} for p, q in itens]}


def test_resumo_do_dia():
    passada = HOJE - timedelta(days=7)
    vendas = [
        _venda(HOJE, 10, 100, [(1, 2)]), _venda(HOJE, 10, 50, [(2, 1), (1, 1)]),
        _venda(HOJE, 17, 30, [(2, 4)]),
        _venda(passada, 10, 120), _venda(HOJE - timedelta(days=14), 10, 40),
        {"status": "CANCELADA", "valor_total": 999, "data": f"{HOJE}T10:00:00", "itens": []},
    ]
    movs = [{"tipo": "PAGAMENTO", "valor": 60, "data": f"{HOJE}T09:00:00"},
            {"tipo": "PAGAMENTO", "valor": 10, "data": f"{passada}T09:00:00"},
            {"tipo": "COMPRA", "valor": 80, "data": f"{HOJE}T09:00:00"}]
    produtos = {1: {"nome": "Sandália"}, 2: {"nome": "Sabonete"}}
    r = resumo_inicio(vendas, {"vendas_hoje": 180, "vendas_hoje_qtd": 3, "saldo_caixa": 412},
                      movs, produtos, hoje=HOJE)
    assert r["nota_vendas"] == "3 vendas · +50% que quinta passada"
    assert r["ticket"] == 60
    assert r["recebido_fiado"] == 60 and r["pagamentos_fiado"] == 1
    horas = {h: (hoje, media) for h, hoje, media in r["horas"]}
    assert horas[10] == (150, (120 + 40) / 4)
    assert horas[17] == (30, 0)
    assert r["mais_vendidos"] == [("Sabonete", 5), ("Sandália", 3)]


def test_mes_e_ano_para_o_cartao_de_destaque():
    mes_passado = date(2026, 10, 3)
    vendas = [_venda(HOJE, 10, 100), _venda(HOJE - timedelta(days=2), 11, 50),
              _venda(mes_passado, 9, 200), _venda(date(2026, 1, 15), 9, 30)]
    r = resumo_inicio(vendas, {"vendas_hoje": 100, "vendas_hoje_qtd": 1}, [], {}, hoje=HOJE, hora_atual=23)
    mes = modo_destaque(r, "mes")
    assert mes["total"] == 150 and mes["destaque"] == 4          # dia 5 = indice 4
    assert len(mes["barras"]) == 30                              # novembro
    assert mes["barras"][4] == ("5", 100.0, None) and mes["barras"][2] == ("3", 50.0, None)
    assert mes["nota"] == "2 vendas · -25% que outubro até o dia 5"   # 150 x 200 (so' dias 1..5)
    ano = modo_destaque(r, "ano")
    assert ano["total"] == 380 and ano["destaque"] == 10 and ano["nota"] == "4 vendas em 2026"
    assert ano["barras"][0] == ("jan", 30.0, None) and ano["barras"][9] == ("out", 200.0, None)
    hoje = modo_destaque(r, "hoje")
    assert hoje["total"] == 100 and hoje["destaque"] is None and len(hoje["barras"]) == 12


def test_comparacao_so_ate_a_mesma_hora():
    passada = HOJE - timedelta(days=7)
    vendas = [_venda(HOJE, 9, 100), _venda(passada, 9, 100), _venda(passada, 17, 900)]
    # de manha (10h) o dia passado so conta ate as 10h: 100 x 100 = +0%
    r = resumo_inicio(vendas, {"vendas_hoje": 100, "vendas_hoje_qtd": 1}, [], {}, hoje=HOJE, hora_atual=10)
    assert "+0% que quinta passada até as 10h" in r["nota_vendas"]
    # dia fechado: compara o dia inteiro (100 x 1000)
    r = resumo_inicio(vendas, {"vendas_hoje": 100, "vendas_hoje_qtd": 1}, [], {}, hoje=HOJE)
    assert "-90% que quinta passada" in r["nota_vendas"] and "até" not in r["nota_vendas"]


def test_nomes_repetidos_nos_mais_vendidos_ganham_o_codigo():
    vendas = [_venda(HOJE, 10, 10, [(1, 3), (2, 2), (3, 1)])]
    produtos = {1: {"nome": "CAMISA", "codigo": "160728"}, 2: {"nome": "CAMISA", "codigo": "160726"},
                3: {"nome": "BLUSA", "codigo": "160727"}}
    r = resumo_inicio(vendas, {}, [], produtos, hoje=HOJE)
    assert r["mais_vendidos"] == [("CAMISA · 160728", 3), ("CAMISA · 160726", 2), ("BLUSA", 1)]
