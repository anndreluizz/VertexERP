from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import exigir_permissao, get_db
from app.core.fiscal import fiscal_ligado
from app.schemas.fiscal import (
    LojaFiscalResponse,
    LojaFiscalUpdate,
    ProdutosFiscaisResponse,
    ProdutosFiscaisUpdate,
    ProdutosFiscaisUpdateResponse,
)
from app.services.fiscal_service import FiscalService


def exigir_fiscal_ligado():
    if not fiscal_ligado():
        raise HTTPException(
            status_code=403,
            detail="A nota fiscal não está ligada nesta instalação.",
        )


# chave fora do catalogo de permissoes de proposito: por enquanto so' o
# administrador passa, e a leitura da tela nao enche o log de auditoria
exigir_fiscal = exigir_permissao("fiscal.gerenciar", auditar=False)

router = APIRouter(
    prefix="/fiscal",
    tags=["Fiscal"],
    dependencies=[Depends(exigir_fiscal_ligado), Depends(exigir_fiscal)],
)


@router.get("/lojas/{loja_id}", response_model=LojaFiscalResponse)
def buscar_loja_fiscal(loja_id: int, db: Session = Depends(get_db)):
    return FiscalService.buscar_loja(db, loja_id)


@router.put("/lojas/{loja_id}", response_model=LojaFiscalResponse)
def atualizar_loja_fiscal(
    loja_id: int, dados: LojaFiscalUpdate, db: Session = Depends(get_db)
):
    return FiscalService.atualizar_loja(db, loja_id, dados)


@router.get("/produtos", response_model=ProdutosFiscaisResponse)
def listar_produtos_fiscais(
    pendentes: bool = False,
    busca: str | None = None,
    categoria: str | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return FiscalService.listar_produtos(
        db, pendentes, busca, categoria, skip, limit
    )


@router.put("/produtos", response_model=ProdutosFiscaisUpdateResponse)
def preencher_produtos_fiscais(
    dados: ProdutosFiscaisUpdate, db: Session = Depends(get_db)
):
    return {"alterados": FiscalService.preencher_produtos(db, dados)}
