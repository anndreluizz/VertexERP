"""Token de login (PyJWT): so' vale HS256 assinado com a nossa chave e no prazo."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.auth import jwt as auth_jwt
from app.auth.dependencies import get_current_user


def _status(token, db=None):
    credenciais = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    with pytest.raises(HTTPException) as erro:
        get_current_user(credenciais, db)
    return erro.value.status_code


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def test_token_emitido_abre_com_a_mesma_chave():
    token = auth_jwt.criar_token({"sub": "a@b.com", "id": 7})
    dados = jwt.decode(token, auth_jwt.SECRET_KEY, algorithms=["HS256"])
    assert (dados["sub"], dados["id"]) == ("a@b.com", 7)


def test_formato_igual_ao_da_biblioteca_antiga():
    """Quem ja' estava logado antes da atualizacao continua entrando."""
    corpo = _b64(b'{"alg":"HS256","typ":"JWT"}') + "." + _b64(
        json.dumps({"sub": "a@b.com", "id": 7, "exp": 4102444800}).encode()
    )
    assinatura = hmac.new(auth_jwt.SECRET_KEY.encode(), corpo.encode(), hashlib.sha256).digest()
    dados = jwt.decode(f"{corpo}.{_b64(assinatura)}", auth_jwt.SECRET_KEY, algorithms=["HS256"])
    assert dados["id"] == 7


@pytest.mark.parametrize("token", ["", "lixo", "a.b.c"])
def test_token_malformado_e_401(token):
    assert _status(token) == 401


def test_token_vencido_chave_errada_e_sem_assinatura_sao_401():
    futuro = datetime.now(timezone.utc) + timedelta(hours=1)
    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert _status(jwt.encode({"id": 1, "exp": passado}, auth_jwt.SECRET_KEY, algorithm="HS256")) == 401
    assert _status(jwt.encode({"id": 1, "exp": futuro}, "outra-chave-" * 4, algorithm="HS256")) == 401
    assert _status(jwt.encode({"id": 1, "exp": futuro}, None, algorithm="none")) == 401
    assert _status(jwt.encode({"id": 1, "exp": futuro}, auth_jwt.SECRET_KEY, algorithm="HS512")) == 401
