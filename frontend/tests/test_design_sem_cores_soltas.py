"""Catraca de design: cor hexadecimal nova em tela e' regressao.

Telas devem usar `design.tokens` (muda com o tema claro/escuro). Restam so'
as excecoes legitimas: branco sobre cor, documentos HTML de impressao/PDF
(sempre em papel claro) e a paleta de categorias do PDV. Se este teste
falhar, use um token; se for mesmo uma excecao, atualize o teto abaixo."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TETO_TOTAL = 46
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def _contar(pasta):
    return sum(len(HEX.findall(p.read_text(encoding="utf-8")))
               for p in (RAIZ / pasta).rglob("*.py"))


def test_cores_soltas_nao_aumentam():
    assert _contar("telas") + _contar("widgets") <= TETO_TOTAL
