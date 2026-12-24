"""licenca (mensalidade do Vertex)

Toda loja comeca no periodo gratis; o acesso vitalicio e' liberado no
servidor de licencas, loja por loja.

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


def upgrade() -> None:
    licenca = op.create_table(
        'licenca',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('instalacao_id', sa.String(36), nullable=False),
        sa.Column('inicio_teste', sa.Date(), nullable=False),
        sa.Column('token', sa.Text(), nullable=True),
    )
    op.bulk_insert(licenca, [{
        'id': 1,
        'instalacao_id': str(uuid.uuid4()),
        'inicio_teste': date.today(),
        'token': None,
    }])


def downgrade() -> None:
    op.drop_table('licenca')
