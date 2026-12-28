"""O PC-servidor nunca pode pedir IP: espera o próprio backend ligar."""
import importlib.util
import os
import sys
import time

import pytest
import requests

from services import api, servidor_local
from telas import aguardar_servidor, conectar_servidor

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def instalado(tmp_path, monkeypatch):
    exe = tmp_path / "VertexERP-Frontend" / "VertexERP-Frontend.exe"
    exe.parent.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    return tmp_path


@pytest.fixture
def launcher(monkeypatch):
    monkeypatch.syspath_prepend(_RAIZ)
    spec = importlib.util.spec_from_file_location(
        "launcher", os.path.join(_RAIZ, "launcher.py")
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "obter_trava", lambda: False)  # ja' tem um aberto
    return modulo


def test_so_e_servidor_com_o_backend_ao_lado(instalado):
    assert servidor_local.raiz_servidor() is None  # terminal
    (instalado / "VertexERP-Backend").mkdir()
    assert servidor_local.raiz_servidor() == str(instalado)


def test_endereco_deste_pc(monkeypatch):
    monkeypatch.setattr(api, "URL", "https://127.0.0.1:58734")
    assert servidor_local.usando_este_pc()
    monkeypatch.setattr(api, "URL", "https://192.168.0.10:58734")
    assert not servidor_local.usando_este_pc()


def test_espera_ate_o_backend_responder(_qapp, monkeypatch):
    respostas = [requests.ConnectionError(), requests.Timeout(), False]

    def existe():
        r = respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(api, "existe_usuario", existe)
    monkeypatch.setattr(aguardar_servidor, "_INTERVALO_MS", 1)
    espera = aguardar_servidor.AguardarServidorDialog()
    # processEvents e nao exec(): o laco completo tambem apagaria restos
    # de telas de outros testes e derruba a suite inteira
    limite = time.monotonic() + 5
    while espera.existe is None and time.monotonic() < limite:
        time.sleep(0.005)
        _qapp.processEvents()
    assert espera.result() == espera.DialogCode.Accepted
    assert espera.existe is False and respostas == []


def test_botao_este_computador_desfaz_ip_salvo_por_engano(instalado, monkeypatch):
    (instalado / "VertexERP-Backend").mkdir()
    salvos = []
    monkeypatch.setattr(api, "URL", "https://192.168.0.10:58734")
    monkeypatch.setattr(conectar_servidor, "carregar_servidor", lambda: "192.168.0.10")
    monkeypatch.setattr(conectar_servidor, "salvar_servidor", salvos.append)
    dialogo = conectar_servidor.ConectarServidorDialog()
    dialogo.usar_este_pc()
    assert dialogo.confirmado and salvos == ["127.0.0.1"]
    assert servidor_local.usando_este_pc()


@pytest.mark.parametrize("pronto, janela_aberta, abre, avisa", [
    (False, False, 0, 1),  # ainda ligando: avisa em vez de pedir IP
    (True, False, 1, 0),   # so' a janela foi fechada: reabre
    (False, True, 0, 0),
])
def test_clique_repetido_no_icone(launcher, monkeypatch, pronto, janela_aberta, abre, avisa):
    abertas, avisos = [], []
    monkeypatch.setattr(launcher, "backend_pronto", lambda: pronto)
    monkeypatch.setattr(launcher, "processo_com_imagem_rodando", lambda _: janela_aberta)
    monkeypatch.setattr(launcher, "iniciar_frontend", lambda: abertas.append(1))
    monkeypatch.setattr(launcher, "_mostrar_aviso", lambda *a: avisos.append(a))
    launcher.main()
    assert (len(abertas), len(avisos)) == (abre, avisa)
