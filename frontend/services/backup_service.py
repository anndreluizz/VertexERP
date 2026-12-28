from services.api import get, post, put


def listar_backups():

    response = get("/backup/")

    if response.status_code != 200:
        raise Exception(
            f"Falha ao carregar o histórico de backups "
            f"(HTTP {response.status_code}): {response.text}"
        )

    return response.json()


def criar_backup_manual():
    return post("/backup/manual", {})


def escolher_pasta_da_copia(pasta):
    """Ja' volta com a lista atualizada, incluindo o backup que foi copiado."""
    response = put("/backup/copia", {"pasta": pasta})
    if response.status_code != 200:
        try:
            detalhe = response.json().get("detail")
        except Exception:
            detalhe = None
        raise Exception(detalhe if isinstance(detalhe, str) else "Não foi possível usar essa pasta.")
    return response.json()
