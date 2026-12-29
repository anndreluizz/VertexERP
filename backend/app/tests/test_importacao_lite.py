"""Backup do Vertex Lite (SQLite) entrando no ERP."""
import base64
import sqlite3
from decimal import Decimal

import pytest

from app.models.cliente import Cliente
from app.models.conta_pagar import ContaPagar
from app.models.estoque_loja import EstoqueLoja
from app.models.loja import Loja
from app.models.movimento_fiado import MovimentoFiado
from app.models.produto import Produto
from app.models.venda import Venda
from app.repositories.movimento_fiado_repository import MovimentoFiadoRepository

# mesmas tabelas de vertex_lite/projeto/lib/dados.dart (versao 4)
ESQUEMA = """
CREATE TABLE clientes(id INTEGER PRIMARY KEY, nome TEXT NOT NULL, telefone TEXT NOT NULL DEFAULT '',
  apelido TEXT NOT NULL DEFAULT '', limite INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL DEFAULT '2026-01-01', endereco TEXT NOT NULL DEFAULT '',
  observacao TEXT NOT NULL DEFAULT '', cpf TEXT NOT NULL DEFAULT '');
CREATE TABLE produtos(id INTEGER PRIMARY KEY, nome TEXT NOT NULL, codigo TEXT NOT NULL DEFAULT '',
  preco INTEGER NOT NULL, custo INTEGER NOT NULL DEFAULT 0, estoque REAL NOT NULL DEFAULT 0,
  ativo INTEGER NOT NULL DEFAULT 1, estoque_minimo REAL NOT NULL DEFAULT 0);
CREATE TABLE vendas(id INTEGER PRIMARY KEY, cliente_id INTEGER, total INTEGER NOT NULL, forma TEXT NOT NULL,
  descricao TEXT NOT NULL DEFAULT '', data TEXT NOT NULL, cancelada INTEGER NOT NULL DEFAULT 0,
  desconto INTEGER NOT NULL DEFAULT 0);
CREATE TABLE venda_itens(id INTEGER PRIMARY KEY, venda_id INTEGER, produto_id INTEGER, nome TEXT, qtd REAL, preco INTEGER);
CREATE TABLE pagamentos(id INTEGER PRIMARY KEY, cliente_id INTEGER, valor INTEGER, forma TEXT, data TEXT);
CREATE TABLE contas(id INTEGER PRIMARY KEY, descricao TEXT, valor INTEGER, vencimento TEXT, pago_em TEXT);
CREATE TABLE config(chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""
PAGAMENTOS = "CREATE TABLE venda_pagamentos(id INTEGER PRIMARY KEY, venda_id INTEGER, forma TEXT, valor INTEGER);"

DADOS = """
INSERT INTO config VALUES ('loja_nome', 'Mercadinho São João');
INSERT INTO produtos(id, nome, codigo, preco, custo, estoque, ativo, estoque_minimo) VALUES
  (1, 'Arroz 5 kg', '7891234567890', 2890, 2100, 10, 1, 2),
  (2, 'Bolo caseiro', '5', 1500, 0, -3, 1, 0),
  (3, 'Queijo', '', 4999, 3000, 2.5, 1, 0),
  (4, 'Arroz repetido', '7891234567890', 100, 0, 1, 1, 0),
  (5, 'Apagado', '', 100, 0, 1, 0, 0);
INSERT INTO clientes(id, nome, telefone, apelido, limite, ativo, cpf, observacao) VALUES
  (1, 'Maria Silva', '(92) 99999-0001', 'Mariazinha', 20000, 1, '529.982.247-25', 'Paga dia 5'),
  (2, 'João', '', '', 0, 1, '', ''),
  (3, 'João', '', '', 0, 1, '', ''),
  (4, 'Saiu devendo', '', '', 0, 0, '', ''),
  (5, 'Saiu quitado', '', '', 0, 0, '', '');
INSERT INTO vendas(id, cliente_id, total, forma, data, cancelada) VALUES
  (1, 1, 5000, 'fiado', '2026-12-01T10:00:00.000', 0),
  (2, 1, 9900, 'fiado', '2026-12-02T10:00:00.000', 1),
  (3, 2, 3000, 'misto', '2026-12-03T10:00:00.000', 0),
  (4, 4, 700, 'fiado', '2026-11-03T10:00:00.000', 0);
INSERT INTO venda_pagamentos(venda_id, forma, valor) VALUES
  (1, 'fiado', 5000), (2, 'fiado', 9900), (3, 'pix', 2000), (3, 'fiado', 1000), (4, 'fiado', 700);
INSERT INTO pagamentos(cliente_id, valor, forma, data) VALUES (1, 1750, 'pix', '2026-12-05');
INSERT INTO contas(descricao, valor, vencimento, pago_em) VALUES
  ('Luz', 18990, '2027-01-10', NULL), ('Luz', 18990, '2027-01-10', NULL), ('Água', 5000, '2026-12-01', '2026-12-01');
"""


@pytest.fixture()
def lite(tmp_path):
    def criar(extra="", esquema=ESQUEMA + PAGAMENTOS, dados=DADOS):
        caminho = tmp_path / "lite.db"
        caminho.unlink(missing_ok=True)
        con = sqlite3.connect(caminho)
        con.executescript(esquema + dados + extra)
        con.close()
        return {"arquivo_base64": base64.b64encode(caminho.read_bytes()).decode()}
    return criar


@pytest.fixture()
def loja(db):
    nova = Loja(nome="Matriz", ativa=True)
    db.add(nova)
    db.commit()
    return nova


def _enviar(client, headers, corpo, rota="confirmar"):
    return client.post(f"/importar-lite/{rota}", json=corpo, headers=headers)


def test_conferir_mostra_o_resumo_sem_gravar(client, auth_headers, db, loja, lite):
    r = _enviar(client, auth_headers, lite(), "preview")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["loja"] == "Mercadinho São João"
    assert (d["produtos_novos"], d["clientes_novos"]) == (4, 4)
    # 50,00 - 17,50 + 10,00 (parte do misto) + 7,00; venda cancelada fora
    assert (d["fiado_clientes"], d["fiado_total"]) == (3, 49.5)
    assert (d["contas_novas"], d["contas_total"]) == (2, 379.8)
    assert len(d["avisos"]) == 3  # estoque negativo, KG e codigo repetido
    for modelo in (Produto, Cliente, MovimentoFiado, ContaPagar):
        assert db.query(modelo).count() == 0


def test_importa_tudo_certo(client, auth_headers, db, loja, lite):
    assert _enviar(client, auth_headers, lite()).status_code == 200

    p = {x.nome: x for x in db.query(Produto)}
    arroz = p["Arroz 5 kg"]
    assert (arroz.codigo_barras, arroz.preco_venda, arroz.preco_custo) == (
        "7891234567890", Decimal("28.90"), Decimal("21.00"))
    assert (arroz.estoque, arroz.estoque_minimo, arroz.unidade) == (10, 2, "UN")
    assert (p["Bolo caseiro"].codigo, p["Bolo caseiro"].estoque) == ("0005", 0)
    assert (p["Queijo"].estoque, p["Queijo"].unidade) == (Decimal("2.5"), "KG")
    assert p["Arroz repetido"].codigo_barras is None
    por_loja = db.query(EstoqueLoja).filter_by(produto_id=arroz.id, loja_id=loja.id).one()
    assert (por_loja.quantidade, por_loja.estoque_minimo) == (10, 2)

    maria = db.query(Cliente).filter_by(nome="Maria Silva").one()
    assert (maria.cpf_cnpj, maria.limite_credito) == ("529.982.247-25", Decimal("200.00"))
    assert "Mariazinha" in maria.observacoes[0].texto
    assert MovimentoFiadoRepository.saldo_por_cliente(db, maria.id) == Decimal("32.50")
    assert db.query(Cliente).filter_by(nome="João").count() == 2  # dois Joãos diferentes
    assert db.query(Cliente).filter_by(nome="Saiu devendo").one().ativo
    assert db.query(Venda).count() == 0


def test_importar_duas_vezes_nao_duplica(client, auth_headers, db, loja, lite):
    corpo = lite()
    _enviar(client, auth_headers, corpo)
    antes = [db.query(m).count() for m in (Produto, Cliente, MovimentoFiado, ContaPagar)]
    d = _enviar(client, auth_headers, corpo).json()
    assert (d["produtos_novos"], d["clientes_novos"], d["fiado_clientes"], d["contas_novas"]) == (0, 0, 0, 0)
    assert (d["produtos_existentes"], d["clientes_existentes"]) == (4, 4)
    assert [db.query(m).count() for m in (Produto, Cliente, MovimentoFiado, ContaPagar)] == antes


def test_o_que_ja_existe_no_erp_nao_muda(client, auth_headers, db, loja, lite):
    db.add(Produto(codigo="0005", nome="Vela", preco_venda=9, estoque=7))
    db.add(Produto(codigo="A1", codigo_barras="7891234567890", nome="Arroz ERP", preco_venda=30, estoque=99))
    db.add(Cliente(nome="Maria S.", cpf_cnpj="52998224725", telefone="1", ativo=True))
    db.commit()
    assert _enviar(client, auth_headers, lite()).status_code == 200
    db.expire_all()
    arroz = db.query(Produto).filter_by(codigo="A1").one()
    assert (arroz.nome, arroz.preco_venda, arroz.estoque) == ("Arroz ERP", 30, 99)
    assert db.query(Produto).filter_by(codigo="0005").one().nome == "Vela"
    assert db.query(Produto).filter_by(nome="Bolo caseiro").one().codigo != "0005"
    maria = db.query(Cliente).filter_by(cpf_cnpj="52998224725").one()
    assert maria.nome == "Maria S."
    assert MovimentoFiadoRepository.saldo_por_cliente(db, maria.id) == Decimal("32.50")


def test_erro_no_meio_nao_grava_nada(client, auth_headers, db, loja, lite):
    corpo = lite("UPDATE produtos SET preco = 99999999999999 WHERE id = 3;")
    assert _enviar(client, auth_headers, corpo).status_code == 500
    assert db.query(Produto).count() == db.query(Cliente).count() == 0


@pytest.mark.parametrize("corpo", [
    {"arquivo_base64": "não é base64"},
    {"arquivo_base64": base64.b64encode(b"PK\x03\x04 outro arquivo").decode()},
    {"arquivo_base64": base64.b64encode(b"SQLite format 3\x00" + b"x" * 200).decode()},
])
def test_arquivo_errado(client, auth_headers, loja, corpo):
    r = _enviar(client, auth_headers, corpo, "preview")
    assert (r.status_code, r.json()["detail"]) == (400, "Esse arquivo não é um backup do Vertex Lite.")


def test_recusa_banco_com_visao_e_versao_antiga(client, auth_headers, loja, lite):
    r = _enviar(client, auth_headers, lite("CREATE VIEW x AS SELECT 1;"), "preview")
    assert r.status_code == 400
    r = _enviar(client, auth_headers, lite(esquema=ESQUEMA, dados=""), "preview")
    assert "Atualize o app" in r.json()["detail"]


def test_so_administrador(client, auth_headers_comum, lite):
    assert _enviar(client, auth_headers_comum, lite()).status_code == 403
