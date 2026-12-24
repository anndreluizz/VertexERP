"""licenca: maior data ja' vista (relogio atrasado nao estica o prazo)

Revision ID: b5d7f9a1c3e4
Revises: a4c6e8f0b2d3
Create Date: 2026-12-24

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'b5d7f9a1c3e4'
down_revision: Union[str, Sequence[str], None] = 'a4c6e8f0b2d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('licenca', sa.Column('ultima_data', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('licenca', 'ultima_data')
