"""Historicos de transferencias e contagens: vem tudo, nao so' os 100 mais recentes."""
from urllib.parse import parse_qs, urlparse

import pytest

import services.contagem_estoque_service as contagens
import services.estoque_service as estoque


class _Resposta:
    def __init__(self, dados, status_code=200):
        self._dados, self.status_code = dados, status_code

    def json(self):
        return self._dados


@pytest.mark.parametrize("modulo, listar", [
    (estoque, estoque.listar_transferencias),
    (contagens, contagens.listar_contagens),
])
@pytest.mark.parametrize("total", [0, 100, 230, 500, 1203])
def test_traz_todos_os_registros(monkeypatch, modulo, listar, total):
    banco = [{"id": i} for i in range(total)]

    def get(endpoint):
        q = parse_qs(urlparse(endpoint).query)
        skip, limit = int(q.get("skip", ["0"])[0]), int(q.get("limit", ["100"])[0])
        assert limit <= 500  # maximo aceito pela API
        return _Resposta(banco[skip:skip + limit])

    monkeypatch.setattr(modulo, "get", get)
    assert listar() == banco


def test_servidor_com_erro_devolve_vazio(monkeypatch):
    monkeypatch.setattr(estoque, "get", lambda _e: _Resposta(None, 500))
    assert estoque.listar_transferencias() == []
