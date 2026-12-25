"""Divide o pacote da versao em partes e escreve o ultima.json que o
atualizador.py das lojas consulta (o Cloudflare aceita ate' 25 MiB por
arquivo). Precisa do <pacote>.assinatura ao lado (assinar.py).

Uso: python preparar.py VertexERP-<versao>.zip notas.txt
"""

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

TAMANHO_PARTE = 20 * 1024 * 1024


def preparar(origem, notas, destino, tamanho_parte=TAMANHO_PARTE):
    origem, destino = Path(origem), Path(destino)
    nome = re.fullmatch(r"VertexERP-(\d+(?:\.\d+)+)\.zip", origem.name)
    if not nome:
        raise ValueError(f"Nome de pacote inesperado: {origem.name}")

    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)

    soma = hashlib.sha256()
    partes = []
    with open(origem, "rb") as pacote:
        while bloco := pacote.read(tamanho_parte):
            soma.update(bloco)
            partes.append(f"{origem.name}.{len(partes) + 1:03d}")
            (destino / partes[-1]).write_bytes(bloco)
    if not partes:
        raise ValueError("O pacote esta vazio.")

    dados = {
        "versao": nome.group(1),
        "sha256": soma.hexdigest(),
        "assinatura": Path(f"{origem}.assinatura").read_text(encoding="ascii").strip(),
        "partes": partes,
        "notas": notas.strip(),
    }
    (destino / "ultima.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return dados


if __name__ == "__main__":
    resultado = preparar(
        sys.argv[1],
        Path(sys.argv[2]).read_text(encoding="utf-8"),
        Path(__file__).resolve().parent / "publicar",
    )
    print(f"{resultado['versao']}: {len(resultado['partes'])} partes")
