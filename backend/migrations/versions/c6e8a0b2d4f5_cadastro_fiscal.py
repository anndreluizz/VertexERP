"""cadastro fiscal: dados do emitente por loja e campos fiscais do produto

Revision ID: c6e8a0b2d4f5
Revises: b5d7f9a1c3e4
Create Date: 2026-12-26

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'c6e8a0b2d4f5'
down_revision: Union[str, Sequence[str], None] = 'b5d7f9a1c3e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PRODUTO = {'ncm': 8, 'cest': 7, 'cfop': 4, 'csosn': 3, 'origem': 1}
_LOJA = {
    'razao_social': 150, 'nome_fantasia': 150, 'cnpj': 14,
    'inscricao_estadual': 14, 'regime': 20, 'cep': 8, 'logradouro': 150,
    'numero': 20, 'complemento': 60, 'bairro': 60, 'municipio': 60, 'uf': 2,
}


def upgrade() -> None:
    op.create_table(
        'lojas_fiscais',
        sa.Column('loja_id', sa.Integer(), sa.ForeignKey('lojas.id'),
                  primary_key=True, autoincrement=False),
        *(sa.Column(nome, sa.String(tamanho), nullable=True)
          for nome, tamanho in _LOJA.items()),
    )
    for nome, tamanho in _PRODUTO.items():
        op.add_column('produtos', sa.Column(nome, sa.String(tamanho), nullable=True))


def downgrade() -> None:
    for nome in _PRODUTO:
        op.drop_column('produtos', nome)
    op.drop_table('lojas_fiscais')
