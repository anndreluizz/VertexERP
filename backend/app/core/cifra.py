"""Cifra de credenciais guardadas no banco (senha do e-mail, token do WhatsApp).

Sem isso elas ficavam em texto puro e iam parar, legiveis, em cada backup
(inclusive o que sobe pro OneDrive). A chave sai do SECRET_KEY do .env.

- valor cifrado = "enc1:" + token Fernet; o que nao tem o prefixo e' texto
  puro antigo e continua legivel (vira cifrado no proximo salvar, ou na
  migration).
- SECRET_KEY ausente: nao cifra (a chave seria aleatoria a cada start e o
  valor ficaria ilegivel depois).
- SECRET_KEY diferente da que cifrou (ex.: backup restaurado em outro PC):
  le como vazio e avisa no log -- basta digitar a credencial de novo em
  Configuracoes.
"""
import base64
import hashlib
import os
import sys

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

PREFIXO = "enc1:"


def _fernet() -> Fernet | None:
    segredo = os.getenv("SECRET_KEY")
    if not segredo:
        return None
    chave = base64.urlsafe_b64encode(hashlib.sha256(segredo.encode()).digest())
    return Fernet(chave)


def cifrar(valor: str | None) -> str | None:
    if not valor or valor.startswith(PREFIXO):
        return valor
    f = _fernet()
    if f is None:
        return valor
    return PREFIXO + f.encrypt(valor.encode()).decode()


def decifrar(valor: str | None) -> str | None:
    if not valor or not valor.startswith(PREFIXO):
        return valor  # vazio, ou texto puro antigo
    f = _fernet()
    try:
        if f is None:
            raise InvalidToken
        return f.decrypt(valor[len(PREFIXO):].encode()).decode()
    except InvalidToken:
        print(
            "AVISO: credencial guardada nao pode ser lida (SECRET_KEY mudou?) "
            "-- digite de novo em Configuracoes.",
            file=sys.stderr,
        )
        return None


class TextoCifrado(TypeDecorator):
    """Coluna de texto que o banco guarda cifrada e o codigo ve em claro."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return cifrar(value)

    def process_result_value(self, value, dialect):
        return decifrar(value)
