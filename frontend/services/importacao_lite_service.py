import base64

from services.api import endpoint_com_loja, post


def _enviar(rota, conteudo):
    response = post(
        endpoint_com_loja(f"/importar-lite/{rota}"),
        {"arquivo_base64": base64.b64encode(conteudo).decode("ascii")},
    )
    if response.status_code != 200:
        try:
            detalhe = response.json().get("detail")
        except Exception:
            detalhe = None
        raise Exception(
            detalhe if isinstance(detalhe, str)
            else f"O servidor não respondeu como esperado (HTTP {response.status_code})."
        )
    return response.json()


def conferir_lite(conteudo):
    """So' leitura: devolve o que entraria."""
    return _enviar("preview", conteudo)


def importar_lite(conteudo):
    return _enviar("confirmar", conteudo)
