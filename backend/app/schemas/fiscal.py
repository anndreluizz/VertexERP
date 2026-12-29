from app.enums.regime_tributario import RegimeTributario
from app.schemas.base import Schema


class LojaFiscalUpdate(Schema):
    razao_social: str | None = None
    nome_fantasia: str | None = None
    cnpj: str | None = None
    inscricao_estadual: str | None = None
    regime: RegimeTributario | None = None
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    municipio: str | None = None
    uf: str | None = None


class LojaFiscalResponse(LojaFiscalUpdate):
    loja_id: int
    # nomes dos campos que ainda faltam pra poder emitir nota
    faltando: list[str] = []


class ProdutoFiscalResponse(Schema):
    id: int
    codigo: str
    nome: str
    categoria: str | None = None
    ncm: str | None = None
    cest: str | None = None
    cfop: str | None = None
    csosn: str | None = None
    origem: str | None = None
    faltando: list[str] = []


class ProdutosFiscaisResponse(Schema):
    total: int
    pendentes: int
    # quantos produtos o filtro encontrou (a lista vem paginada)
    encontrados: int
    itens: list[ProdutoFiscalResponse]


class ProdutosFiscaisUpdate(Schema):
    """Preenche os produtos escolhidos OU uma categoria inteira. So' os
    campos enviados mudam; null limpa o campo."""

    produto_ids: list[int] | None = None
    categoria: str | None = None
    # True: nao mexe em produto que ja' tem aquele campo preenchido
    so_vazios: bool = False
    ncm: str | None = None
    cest: str | None = None
    cfop: str | None = None
    csosn: str | None = None
    origem: str | None = None


class ProdutosFiscaisUpdateResponse(Schema):
    alterados: int
