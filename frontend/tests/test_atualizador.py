"""Atualizacao automatica do launcher (atualizador.py, na raiz -- fica
aqui porque este e' o job de CI que roda em Windows). Uma atualizacao
errada derruba a loja: comparacao de versao, hash e o "Nao" da loja nao
podem regredir calados."""

import base64
import hashlib
import importlib
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from datetime import date

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _par():
    chave = Ed25519PrivateKey.generate()
    return (base64.b64encode(chave.private_bytes_raw()).decode(),
            base64.b64encode(chave.public_key().public_bytes_raw()).decode())


PRIVADA, PUBLICA = _par()
OUTRA_PRIVADA, OUTRA_PUBLICA = _par()


@pytest.fixture
def atualizador(monkeypatch):
    monkeypatch.syspath_prepend(_RAIZ)
    monkeypatch.syspath_prepend(os.path.join(_RAIZ, "scripts", "atualizacoes"))
    modulo = importlib.import_module("atualizador")
    monkeypatch.setattr(modulo, "CHAVES_PUBLICAS", (PUBLICA,))
    return modulo


def _assinar(versao, sha, privada=PRIVADA):
    mensagem = sys.modules["atualizador"].mensagem_assinada(versao, sha)
    chave = Ed25519PrivateKey.from_private_bytes(base64.b64decode(privada))
    return base64.b64encode(chave.sign(mensagem)).decode()


def test_compara_versao_por_numero_nao_por_texto(atualizador):
    assert atualizador.eh_mais_nova("2026.10.14.10", "2026.10.14.9")
    assert atualizador.eh_mais_nova("2026.10.15.1", "2026.10.14.99")
    assert not atualizador.eh_mais_nova("2026.10.14.1", "2026.10.14.1")
    # instalacao sem versao.txt aceita qualquer versao publicada
    assert atualizador.eh_mais_nova("2026.10.14.1", "0")


def test_versao_local_sem_arquivo_e_zero(atualizador, tmp_path):
    assert atualizador.versao_local(str(tmp_path)) == "0"
    (tmp_path / "versao.txt").write_text("2026.10.14.3\n")
    assert atualizador.versao_local(str(tmp_path)) == "2026.10.14.3"


def _resposta(conteudo):
    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    return Resposta(conteudo)


def _release(zip_bytes, sha=None, assinatura=None):
    sha = sha or hashlib.sha256(zip_bytes).hexdigest()
    dados = {
        "tag_name": "v2026.10.14.5",
        "body": "Caixa com fiado separado",
        "assets": [
            {"name": "VertexERP-2026.10.14.5.zip", "browser_download_url": "https://x/zip"},
            {"name": "VertexERP-2026.10.14.5.zip.sha256", "browser_download_url": "https://x/sha"},
            {"name": "VertexERP-2026.10.14.5.zip.assinatura", "browser_download_url": "https://x/ass"},
        ],
    }
    arquivos = {
        "https://api.github.com/repos/anndreluizz/VertexERP/releases/latest": json.dumps(dados).encode(),
        "https://x/zip": zip_bytes,
        "https://x/sha": f"{sha}  VertexERP-2026.10.14.5.zip\n".encode(),
        "https://x/ass": (assinatura or _assinar("2026.10.14.5", sha)).encode(),
    }
    return _abrir(arquivos)


def _abrir(arquivos):
    def abrir(pedido, timeout=None):
        if pedido.full_url not in arquivos:
            raise OSError(f"404 {pedido.full_url}")
        return _resposta(arquivos[pedido.full_url])

    return abrir


def _publicado(atualizador, tmp_path, tamanho_parte=50, **trocas):
    """O que o preparar.py do release publica, servido no endereco proprio."""
    origem = tmp_path / "VertexERP-2026.10.14.5.zip"
    origem.write_bytes(_zip_pacote())
    importlib.import_module("assinar").assinar(origem, PRIVADA)
    dados = importlib.import_module("preparar").preparar(origem, "Endereço próprio\n", tmp_path / "publicar", tamanho_parte)
    arquivos = {
        f"{atualizador.URL_ATUALIZACOES}/{p.name}": p.read_bytes()
        for p in (tmp_path / "publicar").iterdir()
    }
    arquivos[f"{atualizador.URL_ATUALIZACOES}/ultima.json"] = json.dumps({**dados, **trocas}).encode()
    return arquivos


def _zip_pacote():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as pacote:
        pacote.writestr("atualizar.ps1", "# script")
        pacote.writestr("versao.txt", "2026.10.14.5")
    return buffer.getvalue()


def test_baixa_confere_hash_e_extrai(atualizador, tmp_path):
    abrir = _release(_zip_pacote())
    release = atualizador.buscar_ultima_versao(abrir)
    assert release["versao"] == "2026.10.14.5"

    pasta = atualizador.preparar_pacote(str(tmp_path), release, abrir)

    assert open(os.path.join(pasta, "versao.txt")).read() == "2026.10.14.5"
    assert not list((tmp_path / "atualizacoes").glob("*.zip"))


def test_hash_errado_nao_extrai_nada(atualizador, tmp_path):
    abrir = _release(_zip_pacote(), sha="0" * 64)
    release = atualizador.buscar_ultima_versao(abrir)

    with pytest.raises(RuntimeError, match="corrompido"):
        atualizador.preparar_pacote(str(tmp_path), release, abrir)

    assert not (tmp_path / "atualizacoes" / "2026.10.14.5").exists()


def test_endereco_proprio_junta_as_partes_e_extrai(atualizador, tmp_path):
    abrir = _abrir(_publicado(atualizador, tmp_path))
    release = atualizador.buscar_ultima_versao(abrir)
    assert (release["versao"], release["notas"]) == ("2026.10.14.5", "Endereço próprio")
    assert len(release["urls"]) > 2

    pasta = atualizador.preparar_pacote(str(tmp_path / "loja"), release, abrir)

    assert open(os.path.join(pasta, "versao.txt")).read() == "2026.10.14.5"
    assert os.listdir(tmp_path / "loja" / "atualizacoes") == ["2026.10.14.5"]


def test_parte_trocada_nao_extrai_nada(atualizador, tmp_path):
    arquivos = _publicado(atualizador, tmp_path)
    release = atualizador.buscar_ultima_versao(_abrir(arquivos))
    arquivos[release["urls"][1]] = b"pagina de erro"

    with pytest.raises(RuntimeError, match="corrompido"):
        atualizador.preparar_pacote(str(tmp_path / "loja"), release, _abrir(arquivos))

    assert os.listdir(tmp_path / "loja" / "atualizacoes") == []


@pytest.mark.parametrize("trocas", [
    {"versao": "../../Windows"}, {"sha256": "x"}, {"partes": []},
    {"partes": ["https://outro/x.zip"]}, {"partes": ["VertexERP-2026.10.14.5.zip.002"]},
])
def test_ultima_json_fora_do_formato_cai_no_github(atualizador, tmp_path, trocas):
    github = _release(_zip_pacote())
    proprio = _abrir(_publicado(atualizador, tmp_path, **trocas))

    def abrir(pedido, timeout=None):
        return (proprio if atualizador.URL_ATUALIZACOES in pedido.full_url else github)(pedido)

    assert atualizador.buscar_ultima_versao(abrir)["urls"] == ["https://x/zip"]


@pytest.mark.parametrize("falsa", [
    None, "", "lixo", "ação",
    lambda sha: _assinar("2026.10.14.5", sha, OUTRA_PRIVADA),
    lambda sha: _assinar("2026.10.14.4", sha),
    lambda sha: _assinar("2026.10.14.5", "0" * 64),
])
def test_assinatura_invalida_nem_pergunta_pra_loja(atualizador, tmp_path, falsa):
    sha = hashlib.sha256(_zip_pacote()).hexdigest()
    falsa = falsa(sha) if callable(falsa) else falsa
    proprio = _abrir(_publicado(atualizador, tmp_path, assinatura=falsa))
    github = _release(_zip_pacote(), assinatura=falsa or "lixo")

    def abrir(pedido, timeout=None):
        return (proprio if atualizador.URL_ATUALIZACOES in pedido.full_url else github)(pedido)

    def perguntar(*args):
        raise AssertionError("ofereceu versao sem assinatura valida")

    assert not atualizador.verificar_uma_vez(
        str(tmp_path), perguntar, lambda *a: None,
        buscar=lambda: atualizador.buscar_ultima_versao(abrir),
    )
    assert "assinatura" in (tmp_path / "atualizacao_log.txt").read_text(encoding="utf-8")


def test_troca_de_chave_aceita_a_antiga_e_a_nova(atualizador, monkeypatch):
    monkeypatch.setattr(atualizador, "CHAVES_PUBLICAS", (PUBLICA, OUTRA_PUBLICA))
    for privada in (PRIVADA, OUTRA_PRIVADA):
        atualizador.conferir_assinatura("1.2", "ab", _assinar("1.2", "ab", privada))


def test_assinar_com_a_chave_errada_nao_gera_arquivo(atualizador, tmp_path):
    origem = tmp_path / "VertexERP-2026.10.14.5.zip"
    origem.write_bytes(_zip_pacote())
    with pytest.raises(ValueError, match="assinatura"):
        importlib.import_module("assinar").assinar(origem, OUTRA_PRIVADA)
    assert not (tmp_path / "VertexERP-2026.10.14.5.zip.assinatura").exists()


def test_os_dois_enderecos_fora_do_ar_avisa_os_dois_no_log(atualizador):
    with pytest.raises(RuntimeError, match="ultima.json.*GitHub"):
        atualizador.buscar_ultima_versao(_abrir({}))


def test_nao_da_loja_so_pergunta_de_novo_amanha(atualizador, tmp_path):
    release = {"versao": "2026.10.14.5", "urls": [], "sha256": "", "notas": ""}
    perguntas = []

    def perguntar(versao, notas):
        perguntas.append(versao)
        return False

    def nao_pode_instalar(*args):
        raise AssertionError("instalou sem a loja aceitar")

    for _ in range(2):
        atualizador.verificar_uma_vez(
            str(tmp_path), perguntar, lambda *a: None,
            buscar=lambda: release, preparar=nao_pode_instalar, instalar=nao_pode_instalar,
        )

    assert perguntas == ["2026.10.14.5"]
    assert (tmp_path / "atualizacao_adiada.txt").read_text() == date.today().isoformat()


def test_sim_da_loja_baixa_e_instala(atualizador, tmp_path):
    release = {"versao": "2026.10.14.5", "urls": [], "sha256": "", "notas": ""}
    chamadas = []

    disparou = atualizador.verificar_uma_vez(
        str(tmp_path), lambda *a: True, lambda *a: None,
        buscar=lambda: release,
        preparar=lambda base, rel: chamadas.append("preparar") or "pasta",
        instalar=lambda base, pasta: chamadas.append(("instalar", pasta)),
    )

    assert disparou
    assert chamadas == ["preparar", ("instalar", "pasta")]


def test_ja_atualizado_nem_pergunta(atualizador, tmp_path):
    (tmp_path / "versao.txt").write_text("2026.10.14.5")
    release = {"versao": "2026.10.14.5", "urls": [], "sha256": "", "notas": ""}

    def perguntar(*args):
        raise AssertionError("perguntou sem ter versao nova")

    assert not atualizador.verificar_uma_vez(
        str(tmp_path), perguntar, lambda *a: None, buscar=lambda: release,
    )


def test_sem_internet_nao_incomoda(atualizador, tmp_path):
    def buscar():
        raise OSError("sem rede")

    def perguntar(*args):
        raise AssertionError("perguntou sem conseguir consultar")

    assert not atualizador.verificar_uma_vez(
        str(tmp_path), perguntar, lambda *a: None, buscar=buscar,
    )
    assert "sem rede" in (tmp_path / "atualizacao_log.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("final, completo", [
    ("-- PostgreSQL database dump complete\n--\n\n", True),
    ("-- PostgreSQL database dump complete\n--\n\n\\unrestrict lVTctoQAfj\n\n", True),
    ("COPY public.vendas (id) FROM stdin;\n1\n", False),
    ("", False),
])
def test_atualizar_ps1_reconhece_backup_completo(tmp_path, final, completo):
    """Com o pg_dump 17.6+ todo backup parecia incompleto e a loja nao
    conseguia atualizar ("O backup do banco falhou")."""
    with open(os.path.join(_RAIZ, "scripts", "atualizar.ps1"), encoding="utf-8-sig") as arquivo:
        funcao = re.search(r"^function Backup-Completo.*?^}", arquivo.read(), re.M | re.S).group()
    dump = tmp_path / "antes.sql"
    dump.write_text(final)
    teste = tmp_path / "teste.ps1"
    teste.write_text(f"{funcao}\nBackup-Completo '{dump}'\n", encoding="utf-8-sig")
    saida = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(teste)],
        capture_output=True, text=True,
    )
    assert saida.stdout.strip() == str(completo)


def test_instalacao_roda_mesmo_o_atualizar_ps1(atualizador, tmp_path):
    """O launcher mandava 'instalar' e o powershell (DETACHED_PROCESS)
    saia sem rodar nada -- a loja nunca atualizava, sem erro nenhum."""
    marca = tmp_path / "rodou.txt"
    (tmp_path / "atualizar.ps1").write_text(
        'param([string]$Raiz)\nSet-Content -Path "$Raiz\\rodou.txt" -Value ok\n',
        encoding="utf-8",
    )

    atualizador.iniciar_instalacao(str(tmp_path), str(tmp_path))

    for _ in range(60):
        if marca.exists():
            break
        time.sleep(0.5)
    assert marca.exists()


def _funcoes_ps1(*nomes):
    with open(os.path.join(_RAIZ, "scripts", "atualizar.ps1"), encoding="utf-8-sig") as arquivo:
        script = arquivo.read()
    return "\n".join(
        re.search(rf"^function {nome} \{{.*?^\}}", script, re.S | re.M).group() for nome in nomes
    )


def _rodar_ps1(tmp_path, texto):
    teste = tmp_path / "teste.ps1"
    teste.write_text(texto, encoding="utf-8-sig")
    saida = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(teste)],
        capture_output=True, text=True, timeout=60,
    )
    assert saida.returncode == 0, saida.stderr
    return saida.stdout.split()


# relogio de mentira: $t = segundos desde que o Vertex foi aberto
@pytest.mark.parametrize("launcher, backend, porta, subiu, no_maximo", [
    ("$true", "$t -gt 30", "$t -gt 40", True, 60),
    # PC lento: 10 min so' de backup e Postgres, porta abre aos 14 min
    ("$true", "$t -gt 600", "$t -gt 840", True, 860),
    # morreu na primeira (antivirus) e o launcher subiu de novo
    ("$true", "($t -gt 30 -and $t -lt 50) -or $t -gt 60", "$t -gt 200", True, 220),
    # backend morreu de vez, launcher parado na janela de erro
    ("$true", "$t -gt 30 -and $t -lt 50", "$false", False, 130),
    # launcher nem ficou aberto
    ("$t -lt 5", "$false", "$false", False, 80),
    # abre a porta e cai logo depois, sempre
    ("$true", "$false", "$true", False, 60),
    # travado: nem morre nem responde
    ("$true", "$true", "$false", False, 1210),
])
def test_espera_pc_lento_mas_nao_espera_quem_morreu(
        tmp_path, launcher, backend, porta, subiu, no_maximo):
    resultado, segundos = _rodar_ps1(tmp_path, f"""
$script:t = 0
function Get-Date {{ ([datetime]"2026-01-01").AddSeconds($script:t) }}
function Start-Sleep($s) {{ $script:t += $s }}
function Log($x) {{}}
function Processos($nome) {{
    if ($nome -eq "VertexERP") {{ if ({launcher}) {{ "p" }} }}
    elseif ({backend}) {{ "p" }}
}}
{_funcoes_ps1("Servidor-Subiu")}
function Porta-Aberta {{ {porta} }}
Servidor-Subiu
$script:t
""")
    assert resultado == str(subiu)
    assert int(segundos) <= no_maximo


def test_guarda_o_registro_do_servidor_que_nao_abriu(tmp_path):
    pasta = tmp_path / "VertexERP-Backend"
    pasta.mkdir()
    chamar = f"""
$Raiz = "{tmp_path}"; $Versao = "9.9"
function Log($x) {{}}
{_funcoes_ps1("Guardar-Registro")}
Guardar-Registro
"""
    _rodar_ps1(tmp_path, chamar)  # sem registro: segue em frente
    assert not (tmp_path / "atualizacao_erro.txt").exists()
    (pasta / "backend_log.txt").write_text("motivo da migração\n", encoding="utf-8")
    _rodar_ps1(tmp_path, chamar)
    guardado = (tmp_path / "atualizacao_erro.txt").read_text(encoding="utf-8-sig")
    assert "9.9" in guardado and "motivo da migração" in guardado
