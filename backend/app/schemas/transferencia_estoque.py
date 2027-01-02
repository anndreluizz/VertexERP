from datetime import datetime

from app.schemas.base import Quantidade, QuantidadePositiva, Schema


class TransferenciaEstoqueCreate(Schema):
    produto_id: int
    loja_destino_id: int
    quantidade: QuantidadePositiva
    motivo: str | None = None


class TransferenciaEstoqueResponse(Schema):
    id: int
    produto_id: int
    loja_origem_id: int
    loja_destino_id: int
    quantidade: Quantidade
    usuario_id: int
    motivo: str | None = None
    data: datetime
