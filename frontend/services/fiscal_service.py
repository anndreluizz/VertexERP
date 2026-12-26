from urllib.parse import urlencode

from services.api import get, put
from utils.erros import mensagem_de_erro


def _dados(response):
    if response.status_code != 200:
        try:
            erro = response.json().get("detail") or response.text
        except Exception:
            erro = response.text
        raise Exception(mensagem_de_erro(erro))
    return response.json()


def buscar_loja_fiscal(loja_id):
    return _dados(get(f"/fiscal/lojas/{loja_id}"))


def salvar_loja_fiscal(loja_id, dados):
    return _dados(put(f"/fiscal/lojas/{loja_id}", dados))


def listar_produtos_fiscais(pendentes=False, busca="", categoria=None, limit=500):
    filtros = {"pendentes": str(bool(pendentes)).lower(), "limit": limit}
    if busca:
        filtros["busca"] = busca
    if categoria:
        filtros["categoria"] = categoria
    return _dados(get("/fiscal/produtos?" + urlencode(filtros)))


def preencher_produtos_fiscais(dados):
    return _dados(put("/fiscal/produtos", dados))["alterados"]
