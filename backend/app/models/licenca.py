from datetime import date

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Licenca(Base):
    """Assinatura desta instalacao (uma linha so'; ver licenca_service)."""

    __tablename__ = "licenca"

    id: Mapped[int] = mapped_column(primary_key=True)

    # identidade desta loja no servidor de licencas -- vai junto no
    # backup, entao trocar de PC nao perde a assinatura
    instalacao_id: Mapped[str] = mapped_column(String(36), nullable=False)

    inicio_teste: Mapped[date] = mapped_column(Date, nullable=False)

    # ultima resposta ASSINADA do servidor de licencas
    token: Mapped[str | None] = mapped_column(Text, nullable=True)

    # maior data ja' vista neste PC: atrasar o relogio nao estica o prazo.
    # Conferencia com o servidor acerta pela data dele.
    ultima_data: Mapped[date | None] = mapped_column(Date, nullable=True)
