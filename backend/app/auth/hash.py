from passlib.context import CryptContext

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


def gerar_hash(senha: str) -> str:
    return pwd_context.hash(senha)


def verificar_hash(
    senha: str,
    senha_hash: str
):
    return pwd_context.verify(
        senha,
        senha_hash
    )


_SENHAS_FRACAS = {
    "12345678", "123456789", "1234567890", "87654321", "11111111",
    "00000000", "password", "senha123", "12341234", "qwertyui",
    "abcd1234", "senha1234", "admin123",
}


def validar_senha_nova(senha: str) -> None:
    """Regra minima de senha (cadastro, troca e redefinicao). Levanta
    Exception simples -- o handler do main.py devolve 400 com a mensagem."""
    if not senha or len(senha) < 8:
        raise Exception("A senha precisa ter pelo menos 8 caracteres.")
    if len(senha.encode("utf-8")) > 72:
        raise Exception("A senha pode ter no máximo 72 caracteres.")
    if len(set(senha)) == 1 or senha.lower() in _SENHAS_FRACAS:
        raise Exception("Essa senha é fácil demais de adivinhar. Escolha outra.")


_HASH_FALSO = None


def gastar_tempo_de_hash(senha: str) -> None:
    """Login de e-mail inexistente tambem gasta o tempo do bcrypt: sem isso
    a resposta mais rapida entregava quais e-mails existem."""
    global _HASH_FALSO
    if _HASH_FALSO is None:
        _HASH_FALSO = gerar_hash("senha-falsa-so-pra-gastar-tempo")
    verificar_hash(senha, _HASH_FALSO)
