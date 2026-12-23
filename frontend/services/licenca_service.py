from services.api import get, post

# ultima situacao vista (ver PrincipalWindow._checar_licenca): diz se o menu
# de Configuracoes mostra a Assinatura sem bater na rede de novo
_ultima = {}


def _dados(response, falha):
    if response.status_code != 200:
        try:
            detalhe = response.json().get("detail")
        except Exception:
            detalhe = None
        raise Exception(detalhe if isinstance(detalhe, str) else falha)
    return response.json()


def _guardar(situacao):
    global _ultima
    _ultima = situacao
    return situacao


def consultar():
    return _guardar(_dados(get("/licenca/"), "Não foi possível consultar a assinatura."))


def verificar():
    return _guardar(_dados(
        post("/licenca/verificar", {}), "Não foi possível verificar o pagamento."
    ))


def planos():
    return _dados(get("/licenca/planos"), "Não foi possível carregar os planos.")


def assinar(plano, nome, cpf_cnpj, email):
    return _dados(post("/licenca/assinar", {
        "plano": plano, "nome": nome, "cpf_cnpj": cpf_cnpj, "email": email,
    }), "Confira o nome, o CPF ou CNPJ e o e-mail.")["url"]


def tem_cobranca():
    """False com a cobranca desligada ou em loja isenta."""
    return _ultima.get("situacao") not in (None, "DESLIGADA", "ISENTA")
