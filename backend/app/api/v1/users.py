from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    get_current_admin,
    exigir_admin_apos_primeiro_usuario,
)
from app.core.responses import ApiResponse
from app.auth.dependencies import get_db
from app.schemas.user import (
    RedefinirSenhaRequest,
    UserCreate,
    UserUpdate,
    UserResponse,
)
from app.services.user_service import UserService

router = APIRouter(
    prefix="/users",
    tags=["Usuários"],
)

@router.get("/existe")
def existe_usuario(
    db: Session = Depends(get_db),
):
    return ApiResponse.success(
        data={"existe": UserService.existe_usuario(db)},
        message="Verificação concluída.",
    )


@router.post("/")
def criar_usuario(
    dados: UserCreate,
    db: Session = Depends(get_db),
    _autorizacao=Depends(exigir_admin_apos_primeiro_usuario),
):
    try:
        usuario = UserService.criar_usuario(db, dados)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ApiResponse.success(
        data=UserResponse.model_validate(usuario).model_dump(),
        message="Usuário cadastrado com sucesso.",
    )


@router.get("/")
def listar_usuarios(
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    usuarios = UserService.listar_usuarios(db)

    return ApiResponse.success(
        data=[
            UserResponse.model_validate(u).model_dump()
            for u in usuarios
        ],
        message="Usuários listados com sucesso.",
    )


@router.put("/{user_id}")
def atualizar_usuario(
    user_id: int,
    dados: UserUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    try:
        atualizado = UserService.atualizar(db, user_id, dados, usuario)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ApiResponse.success(
        data=UserResponse.model_validate(atualizado).model_dump(),
        message="Usuário atualizado com sucesso.",
    )


@router.delete("/{user_id}")
def excluir_usuario(
    user_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    try:
        UserService.excluir(db, user_id, usuario)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ApiResponse.success(message="Usuário excluído com sucesso.")


@router.put("/{user_id}/senha")
def redefinir_senha(
    user_id: int,
    dados: RedefinirSenhaRequest,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_admin),
):
    try:
        UserService.redefinir_senha(db, user_id, dados.senha_nova)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ApiResponse.success(
        message="Senha redefinida com sucesso.",
    )
