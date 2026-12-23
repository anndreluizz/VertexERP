"""licenca (mensalidade do Vertex)

Quem ja' vendia pelo Vertex antes de existir mensalidade fica isento.

Revision ID: a4c6e8f0b2d3
Revises: c2d3e4f5a6b7
Create Date: 2026-12-23

"""
import uuid
from datetime import date
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'a4c6e8f0b2d3'
down_revision: Union[str, Sequence[str], None] = 'c2d3e4f5a6b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# o primeiro pacote para clientes saiu em 23/12/2026
PRIMEIRO_CLIENTE = date(2026, 12, 23)


def upgrade() -> None:
    licenca = op.create_table(
        'licenca',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('instalacao_id', sa.String(36), nullable=False),
        sa.Column('isenta', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('inicio_teste', sa.Date(), nullable=False),
        sa.Column('token', sa.Text(), nullable=True),
    )
    ja_vendia = op.get_bind().execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM vendas WHERE data < :corte)"),
        {"corte": PRIMEIRO_CLIENTE},
    ).scalar()
    op.bulk_insert(licenca, [{
        'id': 1,
        'instalacao_id': str(uuid.uuid4()),
        'isenta': bool(ja_vendia),
        'inicio_teste': date.today(),
        'token': None,
    }])


def downgrade() -> None:
    op.drop_table('licenca')
