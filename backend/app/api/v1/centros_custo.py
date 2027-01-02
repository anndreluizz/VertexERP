from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import exigir_permissao, get_current_user
from app.auth.dependencies import get_db
from app.schemas.centro_custo import (
    CentroCustoCreate,
    CentroCustoUpdate,
    CentroCustoResponse,
)
from app.services.centro_custo_service import (
    CentroCustoService,
)

router = APIRouter(
    prefix="/centros-custo",
    tags=["Centros de Custo"],
)

@router.get("/", response_model=list[CentroCustoResponse])
def listar(
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return CentroCustoService.listar(db)


@router.post("/", response_model=CentroCustoResponse)
def criar(
    dados: CentroCustoCreate,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return CentroCustoService.criar(db, dados)


@router.put("/{centro_id}", response_model=CentroCustoResponse)
def atualizar(
    centro_id: int,
    dados: CentroCustoUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return CentroCustoService.atualizar(
        db, centro_id, dados
    )


@router.delete("/{centro_id}")
def excluir(
    centro_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(exigir_permissao("centros_custo.excluir")),
):
    CentroCustoService.excluir(db, centro_id)
    return {
        "success": True,
        "message": "Centro de custo excluído com sucesso.",
    }
