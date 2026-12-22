from services.api import post, endpoint_com_loja


# ==========================================
# Criar movimento
# ==========================================

def criar_movimento(
    tipo,
    valor,
    descricao="",
):
    return post(
        endpoint_com_loja("/movimentos-caixa/"),
        {
            "tipo": tipo,
            "valor": valor,
            "descricao": descricao,
        },
    )


# ==========================================
# Sangria
# ==========================================

def criar_sangria(
    valor,
    descricao,
):
    return criar_movimento(
        "SANGRIA",
        valor,
        descricao,
    )


# ==========================================
# Suprimento
# ==========================================

def criar_suprimento(
    valor,
    descricao,
):
    return criar_movimento(
        "SUPRIMENTO",
        valor,
        descricao,
    )
