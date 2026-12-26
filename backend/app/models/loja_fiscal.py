from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class LojaFiscal(Base):
    """Dados do emitente da nota fiscal, um por loja (cada filial tem o
    seu CNPJ e a sua inscricao estadual). Separado de Loja porque so'
    existe pra quem usa a nota fiscal."""

    __tablename__ = "lojas_fiscais"

    loja_id: Mapped[int] = mapped_column(
        ForeignKey("lojas.id"), primary_key=True, autoincrement=False
    )
    razao_social: Mapped[str | None] = mapped_column(String(150))
    nome_fantasia: Mapped[str | None] = mapped_column(String(150))
    cnpj: Mapped[str | None] = mapped_column(String(14))
    inscricao_estadual: Mapped[str | None] = mapped_column(String(14))
    # ver app/enums/regime_tributario.py
    regime: Mapped[str | None] = mapped_column(String(20))
    cep: Mapped[str | None] = mapped_column(String(8))
    logradouro: Mapped[str | None] = mapped_column(String(150))
    numero: Mapped[str | None] = mapped_column(String(20))
    complemento: Mapped[str | None] = mapped_column(String(60))
    bairro: Mapped[str | None] = mapped_column(String(60))
    municipio: Mapped[str | None] = mapped_column(String(60))
    uf: Mapped[str | None] = mapped_column(String(2))
