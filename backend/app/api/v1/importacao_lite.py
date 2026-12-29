from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_admin, get_db, resolver_loja_id
from app.schemas.importacao_lite import ImportarLiteRequest, ResumoImportacaoLite
from app.services.importacao_lite_service import ImportacaoLiteService

router = APIRouter(
    prefix="/importar-lite",
    tags=["Importar do Vertex Lite"],
)


@router.post("/preview", response_model=ResumoImportacaoLite)
def conferir(
    dados: ImportarLiteRequest,
    loja_id: int | None = None,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    return ImportacaoLiteService.importar(
        db, dados.arquivo_base64, usuario.id, resolver_loja_id(db, usuario, loja_id),
    )


@router.post("/confirmar", response_model=ResumoImportacaoLite)
def confirmar(
    dados: ImportarLiteRequest,
    loja_id: int | None = None,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    return ImportacaoLiteService.importar(
        db, dados.arquivo_base64, usuario.id, resolver_loja_id(db, usuario, loja_id),
        gravar=True,
    )
