from datetime import date

from sqlalchemy import Boolean, Date, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Licenca(Base):
    """Assinatura desta instalacao (uma linha so'; ver licenca_service)."""

    __tablename__ = "licenca"

    id: Mapped[int] = mapped_column(primary_key=True)

    # identidade desta loja no servidor de licencas -- vai junto no
    # backup, entao trocar de PC nao perde a assinatura
    instalacao_id: Mapped[str] = mapped_column(String(36), nullable=False)

    # loja que ja' usava o Vertex antes da mensalidade: nunca cobra
    isenta: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    inicio_teste: Mapped[date] = mapped_column(Date, nullable=False)

    # ultima resposta ASSINADA do servidor de licencas
    token: Mapped[str | None] = mapped_column(Text, nullable=True)
