"""perfis existentes ganham as permissoes basicas (vender, abrir caixa...)

Essas acoes eram livres pra qualquer usuario; sem isto, quem tem perfil
pararia de vender ao atualizar.

Revision ID: c6e8a0b2d4f5
Revises: b5d7f9a1c3e4
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'c6e8a0b2d4f5'
down_revision: Union[str, Sequence[str], None] = 'b5d7f9a1c3e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# copia fixa: a migracao nao pode mudar se o catalogo mudar depois
BASICAS = (
    "vendas.criar", "caixa.abrir", "caixa.movimentar",
    "fiado.receber", "clientes.cadastrar", "produtos.cadastrar",
)


def upgrade() -> None:
    for chave in BASICAS:
        op.execute(
            f"UPDATE perfis SET permissoes = array_append(permissoes, '{chave}') "
            f"WHERE NOT ('{chave}' = ANY(permissoes))"
        )


def downgrade() -> None:
    for chave in BASICAS:
        op.execute(f"UPDATE perfis SET permissoes = array_remove(permissoes, '{chave}')")
