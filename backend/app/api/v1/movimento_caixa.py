from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    exigir_permissao,
    get_current_user,
    loja_para_leitura,
    resolver_loja_id,
    usuario_tem_permissao,
)
from app.auth.dependencies import get_db
from app.schemas.movimento_caixa import (
    MovimentoCaixaCreate,
    MovimentoCaixaResponse,
)
from app.services.movimento_caixa_service import (
    MovimentoCaixaService,
)

router = APIRouter(
    prefix="/movimentos-caixa",
    tags=["Movimentos Caixa"],
)

def _so_do_usuario(db, usuario) -> int | None:
    """Sem financeiro.ver (Vendedor), so' os movimentos dos proprios
    caixas -- mesma regra de /caixa e /vendas. None = sem esse filtro."""
    return None if usuario_tem_permissao(db, usuario, "financeiro.ver") else usuario.id


@router.post("/", response_model=MovimentoCaixaResponse)
def criar_movimento(
    dados: MovimentoCaixaCreate,
    loja_id: int | None = None,
    db: Session = Depends(get_db),
    usuario=Depends(exigir_permissao("caixa.movimentar", auditar=False)),
):
    try:
        movimento = MovimentoCaixaService.criar(
            db,
            dados,
            usuario.id,
            resolver_loja_id(db, usuario, loja_id),
        )

        return MovimentoCaixaResponse.model_validate(movimento)

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=str(e),
        )


@router.get("/", response_model=list[MovimentoCaixaResponse])
def listar_movimentos(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    loja_id: int | None = None,
    data_inicio: date | None = None,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    loja_id = loja_para_leitura(usuario, loja_id)
    movimentos = MovimentoCaixaService.listar(
        db, skip, limit, loja_id, data_inicio, _so_do_usuario(db, usuario)
    )

    return [
        MovimentoCaixaResponse.model_validate(m)
        for m in movimentos
    ]


@router.get(
    "/caixa/{caixa_id}",
    response_model=list[MovimentoCaixaResponse],
)
def listar_por_caixa(
    caixa_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    movimentos = MovimentoCaixaService.listar_por_caixa(
        db,
        caixa_id,
        loja_para_leitura(usuario),
        _so_do_usuario(db, usuario),
    )

    return [
        MovimentoCaixaResponse.model_validate(m)
        for m in movimentos
    ]


@router.get(
    "/tipo/{tipo}",
    response_model=list[MovimentoCaixaResponse],
)
def listar_por_tipo(
    tipo: str,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    movimentos = MovimentoCaixaService.listar_por_tipo(
        db, tipo, loja_para_leitura(usuario), _so_do_usuario(db, usuario)
    )

    return [
        MovimentoCaixaResponse.model_validate(m)
        for m in movimentos
    ]
