from datetime import date
from enum import Enum

from pydantic import Field

from app.schemas.base import Schema


class PlanoLicenca(str, Enum):
    MENSAL = "MENSAL"
    ANUAL = "ANUAL"
    PARCELADO = "PARCELADO"  # um ano em 12x no cartao; nao se renova


class LicencaResponse(Schema):
    situacao: str
    plano: str | None = None
    renova: str | None = None  # plano da proxima cobranca; None = cancelada
    vence_em: date | None = None
    limita_em: date | None = None
    pode_vender: bool
    aviso: str | None = None
    codigo: str | None = None  # identifica a loja no servidor de licencas


class ConviteResponse(Schema):
    dias_gratis: int | None = None


class AssinarRequest(Schema):
    plano: PlanoLicenca
    nome: str = Field(min_length=2, max_length=150)
    cpf_cnpj: str = Field(min_length=11, max_length=20)
    email: str = Field(min_length=5, max_length=150)


class TrocarRequest(Schema):
    plano: PlanoLicenca


class AssinarResponse(Schema):
    url: str


class PlanosResponse(Schema):
    mensal: float
    anual: float
    parcela: float | None = None  # cada uma das 12 do PARCELADO; None = nao oferecido
