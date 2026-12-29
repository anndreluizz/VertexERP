"""Retencao e validacao do backup automatico do launcher.py (fica aqui
porque este e' o job de CI que roda em Windows -- launcher.py usa
ctypes.windll). Foi um backup quebrado que fez a loja perder 3
semanas de dados: essa logica nao pode regredir calada."""

import ctypes
import ctypes.wintypes
import importlib.util
import os
import sys
from datetime import datetime, timedelta

import pytest

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def launcher():
    # launcher.py importa o atualizador.py, que mora do lado dele
    if _RAIZ not in sys.path:
        sys.path.insert(0, _RAIZ)
    spec = importlib.util.spec_from_file_location(
        "launcher", os.path.join(_RAIZ, "launcher.py")
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _backups(agora, horas_atras):
    return [(f"b_{h}.sql", agora - timedelta(hours=h)) for h in horas_atras]


def test_relogio_adiantado_nao_apaga_todos_os_backups(launcher):
    agora = datetime(2026, 9, 26, 12, 0)
    arquivos = _backups(agora, range(0, 20 * 4, 4))  # 20 backups, 4h entre eles

    # relogio pulou 5 anos pra frente: tudo "tem mais de 30 dias"
    apagar = launcher._backups_para_apagar(arquivos, agora + timedelta(days=5 * 365))

    mantidos = {c for c, _ in arquivos} - set(apagar)
    assert len(mantidos) == launcher.MINIMO_BACKUPS_MANTIDOS
    # e sao justamente os mais recentes
    assert mantidos == {c for c, _ in arquivos[: launcher.MINIMO_BACKUPS_MANTIDOS]}


def test_janela_de_desligamento_fecha_o_banco_so_no_fim_de_verdade(launcher):
    chamadas = []
    janela = launcher._criar_janela_de_desligamento(lambda: chamadas.append(1))
    assert janela
    try:
        # wParam 0 = desligamento cancelado: o banco tem que continuar de pe
        launcher._user32.SendMessageW(janela, launcher._WM_ENDSESSION, 0, 0)
        assert chamadas == []

        launcher._user32.SendMessageW(janela, launcher._WM_ENDSESSION, 1, 0)
        assert chamadas == [1]
    finally:
        # a janela vive na thread do pytest: se ficar, o processEvents() do Qt
        # dos testes seguintes entrega mensagens a ela e o processo cai com
        # "access violation" (visto no CI da main, 11/11)
        launcher._user32.DestroyWindow.argtypes = [ctypes.wintypes.HWND]
        launcher._user32.DestroyWindow(janela)


def test_depois_dos_dias_completos_fica_o_ultimo_de_cada_dia(launcher):
    agora = datetime(2026, 9, 26, 12, 0)
    recentes = _backups(agora, range(0, 12))  # piso de 10 + folga
    dia_antigo = agora - timedelta(days=10)
    antigos = [
        ("d10_08h.sql", dia_antigo.replace(hour=8)),
        ("d10_16h.sql", dia_antigo.replace(hour=16)),
        ("d10_12h.sql", dia_antigo.replace(hour=12)),
    ]

    apagar = launcher._backups_para_apagar(recentes + antigos, agora)

    assert "d10_16h.sql" not in apagar
    assert {"d10_08h.sql", "d10_12h.sql"} <= set(apagar)


def test_validar_dump_recusa_arquivo_truncado(launcher, tmp_path):
    truncado = tmp_path / "t.sql.tmp"
    truncado.write_text("-- dump\nCOPY public.vendas (id) FROM stdin;\n1\n")

    with pytest.raises(RuntimeError):
        launcher._validar_dump(str(truncado))

    vazio = tmp_path / "v.sql.tmp"
    vazio.write_text("")

    with pytest.raises(RuntimeError):
        launcher._validar_dump(str(vazio))


def test_validar_dump_aceita_dump_completo(launcher, tmp_path):
    completo = tmp_path / "c.sql.tmp"
    completo.write_text("-- dump\n--\n-- PostgreSQL database dump complete\n--\n")

    launcher._validar_dump(str(completo))


def test_trava_de_instancia_unica_bloqueia_a_segunda(launcher):
    # mutex do Windows (nao arquivo com PID): o SO libera sozinho
    # quando o processo morre, entao nunca fica trava orfa apos reboot
    assert launcher.obter_trava() is True
    assert launcher.obter_trava() is False


def test_backup_igual_ao_anterior_e_descartado(launcher, tmp_path, monkeypatch):
    # de hora em hora com a loja fechada o banco nao muda: nao pode
    # encher a pasta (e o OneDrive) de copias identicas
    conteudo = "-- dump\nCOPY public.vendas (id) FROM stdin;\n1\n\.\n\n-- PostgreSQL database dump complete\n"
    anterior = tmp_path / "vertexerp_2026-10-14_080000.sql"
    anterior.write_text(conteudo)

    def pg_dump_falso(args, **kwargs):
        destino = args[args.index("-f") + 1]
        with open(destino, "w") as arquivo:
            arquivo.write(conteudo_atual["valor"])
        return type("R", (), {"returncode": 0, "stderr": ""})()

    conteudo_atual = {"valor": conteudo}
    monkeypatch.setattr(launcher, "_pasta_backups", lambda: str(tmp_path))
    monkeypatch.setattr(launcher, "_pasta_backup_extra", lambda: None)
    monkeypatch.setattr(launcher, "_ler_env", lambda chave: None)
    monkeypatch.setattr(launcher, "_senha_banco", lambda: "x")
    monkeypatch.setattr(launcher.subprocess, "run", pg_dump_falso)

    launcher._fazer_backup()
    assert [p.name for p in tmp_path.iterdir()] == [anterior.name]

    conteudo_atual["valor"] = conteudo.replace("1\n", "2\n")
    launcher._fazer_backup()
    assert len(list(tmp_path.glob("*.sql"))) == 2
    assert not list(tmp_path.glob("*.tmp"))


def test_backup_igual_ainda_vai_pra_copia_que_nao_tem_ele(launcher, tmp_path, monkeypatch):
    # pasta escolhida agora, com a loja parada: esperar a proxima venda
    # deixaria a copia vazia
    conteudo = "-- dump\n-- PostgreSQL database dump complete\n"
    local, copia = tmp_path / "local", tmp_path / "copia"
    local.mkdir()
    copia.mkdir()
    (local / "vertexerp_a.sql").write_text(conteudo)

    def pg_dump_falso(args, **kwargs):
        with open(args[args.index("-f") + 1], "w") as arquivo:
            arquivo.write(conteudo)
        return type("R", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr(launcher, "_pasta_backups", lambda: str(local))
    monkeypatch.setattr(launcher, "_pasta_backup_extra", lambda: str(copia))
    monkeypatch.setattr(launcher, "_senha_banco", lambda: "x")
    monkeypatch.setattr(launcher.subprocess, "run", pg_dump_falso)

    assert launcher._fazer_backup() == (str(copia), None)
    assert [p.name for p in copia.iterdir()] == ["vertexerp_a.sql"]
    assert len(list(local.iterdir())) == 1
