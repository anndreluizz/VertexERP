from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.dependencies import get_current_admin
from app.schemas.backup import BackupItem, BackupListResponse, PastaCopiaRequest
from app.services.backup_service import BackupService

router = APIRouter(
    prefix="/backup",
    tags=["Backup"],
)


@router.get("/", response_model=BackupListResponse)
def listar(usuario=Depends(get_current_admin)):
    return BackupService.resumo()


@router.post("/manual", response_model=BackupItem)
def criar_manual(usuario=Depends(get_current_admin)):
    try:
        return BackupService.criar_manual()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/copia", response_model=BackupListResponse)
def escolher_pasta_da_copia(
    dados: PastaCopiaRequest, request: Request, usuario=Depends(get_current_admin),
):
    # a pasta e' deste PC: de outro caixa o caminho nao existiria aqui, e de
    # fora ninguem pode mandar o banco da loja pra um lugar qualquer
    if not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(
            status_code=403, detail="Escolha a pasta no computador principal da loja.",
        )
    try:
        BackupService.definir_copia(dados.pasta)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return BackupService.resumo()
