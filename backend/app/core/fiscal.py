"""Liga/desliga da nota fiscal. Desligada, nenhuma loja ve nada disso."""
import os


def fiscal_ligado() -> bool:
    # ponytail: variavel no backend/.env enquanto esta em construcao;
    # quando o plano Vertex Fiscal existir, quem decide e' a licenca
    return os.getenv("VERTEX_FISCAL") == "1"
