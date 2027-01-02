"""custo no item da venda, chave da NF-e na compra e estorno de fiado como HAVER

Revision ID: d8f0b2c4e6a7
Revises: c6e8a0b2d4f5
Create Date: 2027-01-02

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'd8f0b2c4e6a7'
down_revision: Union[str, Sequence[str], None] = 'c6e8a0b2d4f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# lancamentos que o sistema criou ao cancelar/devolver; pagamento de verdade
# tem forma_pagamento ou outra descricao
ESTORNOS = (
    "forma_pagamento IS NULL AND (descricao LIKE 'Estorno da venda #%' "
    "OR descricao LIKE 'Devolução da venda #%')"
)


def upgrade() -> None:
    op.add_column("itens_venda", sa.Column("custo_unitario", sa.Numeric(12, 2), nullable=True))
    op.add_column("compras", sa.Column("chave_nfe", sa.String(44), nullable=True))
    op.create_unique_constraint("compras_chave_nfe_key", "compras", ["chave_nfe"])
    # contavam como "pagou" e zeravam os dias de atraso; HAVER abate igual
    op.execute(f"UPDATE movimentos_fiado SET tipo = 'HAVER' WHERE tipo = 'PAGAMENTO' AND {ESTORNOS}")
    # permissao que saiu do catalogo (nenhuma tela cancelava compra)
    op.execute("UPDATE perfis SET permissoes = array_remove(permissoes, 'compras.cancelar')")


def downgrade() -> None:
    op.execute(f"UPDATE movimentos_fiado SET tipo = 'PAGAMENTO' WHERE tipo = 'HAVER' AND {ESTORNOS}")
    op.drop_constraint("compras_chave_nfe_key", "compras", type_="unique")
    op.drop_column("compras", "chave_nfe")
    op.drop_column("itens_venda", "custo_unitario")
