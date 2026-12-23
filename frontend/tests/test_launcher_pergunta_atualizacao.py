"""Janela "Atualizar agora?" do launcher.py: so' atualiza quando a loja
clica no botao de atualizar -- Enter do leitor de codigo de barras, Esc ou
fechar a janela nunca podem derrubar o sistema no meio de uma venda."""

import ctypes
import importlib.util
import os
import sys
from types import SimpleNamespace

import pytest

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def launcher():
    if _RAIZ not in sys.path:
        sys.path.insert(0, _RAIZ)
    spec = importlib.util.spec_from_file_location(
        "launcher", os.path.join(_RAIZ, "launcher.py")
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _windows(monkeypatch, tarefa=None, caixa=None):
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(
        comctl32=SimpleNamespace(**({"TaskDialogIndirect": tarefa} if tarefa else {})),
        user32=SimpleNamespace(MessageBoxW=caixa),
    ))


@pytest.mark.parametrize("botao, atualiza", [(101, True), (102, False), (2, False)])
def test_so_o_botao_de_atualizar_atualiza(launcher, monkeypatch, botao, atualiza):
    vista = {}

    def tarefa(config, escolha, *_):
        vista["padrao"] = config._obj.nDefaultButton
        vista["texto"] = config._obj.pszContent
        vista["notas"] = config._obj.pszExpandedInformation
        escolha._obj.value = botao
        return 0

    _windows(monkeypatch, tarefa)

    assert launcher._perguntar_atualizacao("2026.10.14.5", "Troca mais rápida") is atualiza
    assert vista["padrao"] == launcher._BOTAO_AMANHA
    assert "2026.10.14.5" in vista["texto"]
    assert vista["notas"] == "Troca mais rápida"


@pytest.mark.parametrize("tarefa", [None, lambda *_: -2147467259])
@pytest.mark.parametrize("resposta, atualiza", [(6, True), (7, False)])
def test_sem_a_janela_nova_usa_a_caixa_simples(launcher, monkeypatch, tarefa, resposta, atualiza):
    chamadas = []

    def caixa(_janela, texto, _titulo, opcoes):
        chamadas.append((texto, opcoes))
        return resposta

    _windows(monkeypatch, tarefa, caixa)

    assert launcher._perguntar_atualizacao("2026.10.14.5", "") is atualiza
    texto, opcoes = chamadas[0]
    assert "2026.10.14.5" in texto
    assert opcoes & 0x100  # "Nao" e' o botao padrao
