"""logs_auditoria: somente insercao (gatilho no banco)

Revision ID: b1c2d3e4f5a6
Revises: a9b8c7d6e5f4
Create Date: 2026-12-12 12:00:00.000000

O app nunca edita nem apaga linha do log de auditoria; este gatilho
faz o proprio banco recusar UPDATE, DELETE e TRUNCATE nela. Protege
contra bug e contra quem tem so' acesso ao app. NAO protege contra quem
tem a senha do Postgres (superusuario pode remover o gatilho): e' um
freio contra adulteracao, nao um cofre.

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, Sequence[str], None] = 'a9b8c7d6e5f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        CREATE FUNCTION logs_auditoria_somente_insercao()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION
                'logs_auditoria e somente-insercao: % nao e permitido', TG_OP
                USING ERRCODE = '42501';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER logs_auditoria_sem_alteracao
        BEFORE UPDATE OR DELETE ON logs_auditoria
        FOR EACH ROW EXECUTE FUNCTION logs_auditoria_somente_insercao()
        """
    )
    op.execute(
        """
        CREATE TRIGGER logs_auditoria_sem_truncate
        BEFORE TRUNCATE ON logs_auditoria
        FOR EACH STATEMENT EXECUTE FUNCTION logs_auditoria_somente_insercao()
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER IF EXISTS logs_auditoria_sem_truncate ON logs_auditoria")
    op.execute("DROP TRIGGER IF EXISTS logs_auditoria_sem_alteracao ON logs_auditoria")
    op.execute("DROP FUNCTION IF EXISTS logs_auditoria_somente_insercao()")
