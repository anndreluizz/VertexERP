from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import exigir_permissao, get_current_user
from app.auth.dependencies import get_db
from app.schemas.plano_conta import (
    PlanoContaCreate,
    PlanoContaUpdate,
    PlanoContaResponse,
)
from app.services.plano_conta_service import PlanoContaService

router = APIRouter(
    prefix="/planos-conta",
    tags=["Plano de Contas"],
)

@router.get("/", response_model=list[PlanoContaResponse])
def listar(
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return PlanoContaService.listar(db)


@router.post("/", response_model=PlanoContaResponse)
def criar(
    dados: PlanoContaCreate,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return PlanoContaService.criar(db, dados)


@router.put("/{conta_id}", response_model=PlanoContaResponse)
def atualizar(
    conta_id: int,
    dados: PlanoContaUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return PlanoContaService.atualizar(db, conta_id, dados)


@router.delete("/{conta_id}")
def excluir(
    conta_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(exigir_permissao("plano_contas.excluir")),
):
    PlanoContaService.excluir(db, conta_id)
    return {
        "success": True,
        "message": "Conta excluída com sucesso.",
    }
