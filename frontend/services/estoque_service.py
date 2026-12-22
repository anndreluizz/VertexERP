from services.api import get, post, endpoint_com_loja

_TAMANHO_PAGINA = 500


# ==========================================
# LISTAR MOVIMENTOS
# ==========================================

def listar_movimentos():

    response = get("/estoque/movimentos")

    if response.status_code != 200:
        return []

    return response.json()


def listar_movimentos_por_produto(produto_id):

    response = get(f"/estoque/movimentos/produto/{produto_id}")

    if response.status_code != 200:
        return []

    return response.json()


# ==========================================
# REGISTRAR AJUSTE
# ==========================================

def ajustar_estoque(dados):

    return post(endpoint_com_loja("/estoque/movimentos"), dados)


# ==========================================
# TRANSFERENCIA ENTRE LOJAS
# ==========================================

def listar_transferencias():
    """Todos os registros, varrendo as páginas (sem isso o histórico
    parava nos 100 mais recentes, limite padrão da API)."""

    registros = []

    while True:

        response = get(
            f"/estoque/transferencias?skip={len(registros)}&limit={_TAMANHO_PAGINA}"
        )

        if response.status_code != 200:
            break

        lote = response.json()
        registros.extend(lote)

        if len(lote) < _TAMANHO_PAGINA:
            break

    return registros


def transferir_estoque(dados):

    return post(endpoint_com_loja("/estoque/transferencias"), dados)
