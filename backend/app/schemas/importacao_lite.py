from decimal import Decimal

from app.schemas.base import Schema


class ImportarLiteRequest(Schema):
    # o backup .db do Vertex Lite inteiro, igual as fotos (base64 no JSON)
    arquivo_base64: str


class ResumoImportacaoLite(Schema):
    loja: str | None = None
    produtos_novos: int
    produtos_existentes: int
    clientes_novos: int
    clientes_existentes: int
    fiado_clientes: int
    fiado_total: Decimal
    contas_novas: int
    contas_total: Decimal
    # o que precisa de olho humano (codigo repetido, estoque negativo...)
    avisos: list[str]
