"""cifra a senha do e-mail e o token do WhatsApp da configuracao

Revision ID: d1e2f3a4b5c6
Revises: c7e9a1b3d5f7
Create Date: 2026-12-11 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.cifra import cifrar, decifrar


revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = 'c7e9a1b3d5f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUNAS = {'smtp_senha': 255, 'whatsapp_token': 150}


def _converter(funcao) -> None:
    conn = op.get_bind()
    for linha in conn.execute(
        sa.text("SELECT id, smtp_senha, whatsapp_token FROM configuracoes")
    ).mappings():
        novos = {c: funcao(linha[c]) for c in COLUNAS}
        if any(novos[c] != linha[c] for c in COLUNAS):
            conn.execute(
                sa.text(
                    "UPDATE configuracoes SET smtp_senha=:smtp_senha, "
                    "whatsapp_token=:whatsapp_token WHERE id=:id"
                ),
                {**novos, "id": linha["id"]},
            )


def upgrade() -> None:
    # texto cifrado e' bem maior que a senha original
    for coluna in COLUNAS:
        op.alter_column('configuracoes', coluna, type_=sa.Text(), existing_nullable=True)
    _converter(cifrar)


def downgrade() -> None:
    _converter(decifrar)
    for coluna, tamanho in COLUNAS.items():
        op.alter_column(
            'configuracoes', coluna, type_=sa.String(length=tamanho), existing_nullable=True
        )
