from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_admin, get_current_user, get_db
from app.schemas.licenca import (
    AssinarRequest,
    AssinarResponse,
    ConviteResponse,
    LicencaResponse,
    PlanosResponse,
    TrocarRequest,
)
from app.services.licenca_service import LicencaService

router = APIRouter(prefix="/licenca", tags=["Licença"])


def exigir_licenca_para_vender(db: Session = Depends(get_db)):
    """So' em rota que cria venda nova (ver licenca_service)."""
    situacao = LicencaService.situacao(db)
    if not situacao["pode_vender"]:
        raise HTTPException(status_code=402, detail=situacao["aviso"])


@router.get("/", response_model=LicencaResponse)
def consultar(db: Session = Depends(get_db), usuario=Depends(get_current_user)):
    return LicencaService.situacao(db)


@router.get("/convite", response_model=ConviteResponse)
def convite(db: Session = Depends(get_db)):
    """Tela de login, antes de entrar: so' os dias gratis que faltam."""
    return {"dias_gratis": LicencaService.dias_gratis(db)}


@router.get("/planos", response_model=PlanosResponse)
def planos(usuario=Depends(get_current_admin)):
    return LicencaService.planos()


@router.post("/verificar", response_model=LicencaResponse)
def verificar(db: Session = Depends(get_db), usuario=Depends(get_current_admin)):
    return LicencaService.verificar(db)


@router.post("/trocar", response_model=LicencaResponse)
def trocar(
    dados: TrocarRequest,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    return LicencaService.trocar(db, dados.plano.value)


@router.post("/cancelar", response_model=LicencaResponse)
def cancelar(db: Session = Depends(get_db), usuario=Depends(get_current_admin)):
    return LicencaService.cancelar(db)


@router.post("/assinar", response_model=AssinarResponse)
def assinar(
    dados: AssinarRequest,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    return {"url": LicencaService.assinar(db, dados)}
