"""Assina o pacote da versao: escreve <pacote>.zip.assinatura, que o
atualizador.py das lojas confere antes de oferecer a atualizacao.

Uso: python assinar.py VertexERP-<versao>.zip
     (chave particular em base64 na variavel ATUALIZACAO_CHAVE_PRIVADA)
     python assinar.py --gerar-chave ARQUIVO
     (grava a particular no ARQUIVO e mostra a publica)

Falha se a chave particular nao for a de atualizador.CHAVES_PUBLICAS: as
lojas recusariam a versao, entao ela nem deve ser publicada.
"""

import base64
import os
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import atualizador  # noqa: E402


def assinar(origem, chave_privada):
    origem = Path(origem)
    nome = re.fullmatch(r"VertexERP-(\d+(?:\.\d+)+)\.zip", origem.name)
    if not nome:
        raise ValueError(f"Nome de pacote inesperado: {origem.name}")
    versao, sha256 = nome.group(1), atualizador._sha256(origem)

    chave = Ed25519PrivateKey.from_private_bytes(base64.b64decode(chave_privada, validate=True))
    assinatura = base64.b64encode(
        chave.sign(atualizador.mensagem_assinada(versao, sha256))
    ).decode()
    atualizador.conferir_assinatura(versao, sha256, assinatura)

    destino = Path(f"{origem}.assinatura")
    destino.write_text(assinatura, encoding="ascii")
    return destino


def gerar_chave(arquivo):
    chave = Ed25519PrivateKey.generate()
    # "x": nunca passa por cima de uma chave que ja existe
    with open(arquivo, "x", encoding="ascii") as saida:
        saida.write(base64.b64encode(chave.private_bytes_raw()).decode())
    return base64.b64encode(chave.public_key().public_bytes_raw()).decode()


if __name__ == "__main__":
    if sys.argv[1] == "--gerar-chave":
        print(gerar_chave(sys.argv[2]))
    else:
        privada = os.environ.get("ATUALIZACAO_CHAVE_PRIVADA", "").strip()
        if not privada:
            sys.exit("Falta o segredo ATUALIZACAO_CHAVE_PRIVADA: versao sem assinatura nao e' publicada.")
        print(assinar(sys.argv[1], privada))
