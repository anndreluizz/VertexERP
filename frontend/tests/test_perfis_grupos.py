import ast
from pathlib import Path

from telas.gerenciar_perfis import agrupar_permissoes

CATALOGO = Path(__file__).resolve().parents[2] / "backend/app/auth/permissoes.py"


def _permissoes_do_backend():
    arvore = ast.parse(CATALOGO.read_text(encoding="utf-8"))
    return next(
        ast.literal_eval(n.value) for n in arvore.body
        if isinstance(n, ast.Assign) and n.targets[0].id == "PERMISSOES_DISPONIVEIS"
    )


def test_toda_permissao_do_backend_cai_em_um_grupo_so():
    chaves = list(_permissoes_do_backend())
    agrupadas = [c for _, cs in agrupar_permissoes(chaves) for c in cs]
    assert sorted(agrupadas) == sorted(chaves)


def test_permissao_nova_sem_grupo_vai_pra_outras():
    grupos = dict(agrupar_permissoes(["vendas.cancelar", "algo.novo"]))
    assert grupos["Vendas"] == ["vendas.cancelar"]
    assert grupos["Outras"] == ["algo.novo"]
