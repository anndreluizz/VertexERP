from services.api import get, post


def _dados(response, falha):
    if response.status_code != 200:
        try:
            detalhe = response.json().get("detail")
        except Exception:
            detalhe = None
        raise Exception(detalhe if isinstance(detalhe, str) else falha)
    return response.json()


def consultar():
    return _dados(get("/licenca/"), "Não foi possível consultar a assinatura.")


def verificar():
    return _dados(
        post("/licenca/verificar", {}), "Não foi possível verificar o pagamento."
    )


def planos():
    return _dados(get("/licenca/planos"), "Não foi possível carregar os planos.")


def trocar(plano):
    return _dados(
        post("/licenca/trocar", {"plano": plano}), "Não foi possível trocar de plano."
    )


def cancelar():
    return _dados(post("/licenca/cancelar", {}), "Não foi possível cancelar a assinatura.")


def assinar(plano, nome, cpf_cnpj, email):
    return _dados(post("/licenca/assinar", {
        "plano": plano, "nome": nome, "cpf_cnpj": cpf_cnpj, "email": email,
    }), "Confira o nome, o CPF ou CNPJ e o e-mail.")["url"]
