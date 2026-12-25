"""Atualizacao automatica (usado pelo launcher.py).

Cada merge no main com o CI verde vira uma versao nova (ver
.github/workflows/release.yml), publicada no endereco proprio do Vertex
(o pacote em partes + o sha256 dele) e tambem como Release no GitHub,
que e' a reserva se o endereco proprio nao responder. O
launcher pergunta de tempos em tempos se tem versao nova; se tiver,
confere a assinatura, pergunta pra loja "Atualizar agora?" e, no Sim,
baixa, confere o hash, extrai e chama o atualizar.ps1 DO PACOTE NOVO
(backup do banco, troca das pastas, reabre, volta sozinho pra versao
anterior se der errado).

Tudo aqui e' best-effort: sem internet, servidor fora do ar etc. so' vai
pro atualizacao_log.txt -- nunca pode atrapalhar a loja de vender.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
import zipfile
from datetime import date, datetime

URL_ATUALIZACOES = "https://atualizacoes.vertexerp.workers.dev"

REPOSITORIO = "anndreluizz/VertexERP"
URL_ULTIMA_VERSAO = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"

# Quem publica assina versao + sha256 (scripts/atualizacoes/assinar.py) com
# a chave particular, que nao fica no repositorio. Versao sem assinatura
# valida nem e' oferecida pra loja. Pra trocar de chave: publicar uma versao
# assinada pela antiga com as duas aqui, esperar as lojas atualizarem e so'
# entao assinar com a nova.
CHAVES_PUBLICAS = ("EL2NTizP9v2HGydpYg9hzcx/dS8FU+UaBT+IFdXqXfc=",)  # base64 dos 32 bytes (Ed25519)

ARQUIVO_VERSAO = "versao.txt"
ARQUIVO_ADIADO = "atualizacao_adiada.txt"
ARQUIVO_LOG = "atualizacao_log.txt"
PASTA_ATUALIZACOES = "atualizacoes"

ESPERA_INICIAL_SEGUNDOS = 5 * 60
INTERVALO_SEGUNDOS = 60 * 60

# CREATE_NO_WINDOW, nao DETACHED_PROCESS: powershell sem console nenhum
# (DETACHED) sai na hora com codigo 0 sem rodar o script
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _log(base, texto):
    try:
        with open(os.path.join(base, ARQUIVO_LOG), "a", encoding="utf-8") as arquivo:
            arquivo.write(f"{datetime.now().isoformat(timespec='seconds')} {texto}\n")
    except OSError:
        pass


def versao_local(base):
    """Versao instalada (versao.txt, escrito pelo atualizar.ps1). Sem o
    arquivo = instalacao de antes da atualizacao automatica: "0", que
    perde pra qualquer versao publicada."""
    try:
        with open(os.path.join(base, ARQUIVO_VERSAO), encoding="utf-8") as arquivo:
            return arquivo.read().strip() or "0"
    except OSError:
        return "0"


def _numeros(versao):
    return tuple(int(n) for n in re.findall(r"\d+", versao or ""))


def eh_mais_nova(remota, local):
    return _numeros(remota) > _numeros(local)


def mensagem_assinada(versao, sha256):
    return f"VertexERP atualizacao\n{versao}\n{sha256}".encode()


def conferir_assinatura(versao, sha256, assinatura):
    """Levanta erro se a assinatura (base64) nao for de uma das CHAVES_PUBLICAS."""
    # import aqui: se a biblioteca falhar, a loja fica sem atualizar, nao sem abrir
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        bruta = base64.b64decode(assinatura or "", validate=True)
    except (TypeError, ValueError):
        bruta = b""
    for publica in CHAVES_PUBLICAS:
        chave = Ed25519PublicKey.from_public_bytes(base64.b64decode(publica))
        try:
            chave.verify(bruta, mensagem_assinada(versao, sha256))
            return
        except InvalidSignature:
            continue
    raise ValueError(f"a versao {versao} nao tem uma assinatura valida do Vertex")


def buscar_ultima_versao(abrir=urllib.request.urlopen):
    """Ultima versao publicada, com a assinatura ja conferida: {"versao",
    "notas", "urls", "sha256"} do endereco proprio ou, se ele falhar, do
    GitHub (None se a Release nao tiver o pacote)."""
    try:
        return _buscar_endereco_proprio(abrir)
    except Exception as erro:
        try:
            return _buscar_github(abrir)
        except Exception as erro_github:
            raise RuntimeError(f"{erro} | GitHub: {erro_github}") from erro_github


def _buscar_endereco_proprio(abrir):
    pedido = urllib.request.Request(
        f"{URL_ATUALIZACOES}/ultima.json", headers={"User-Agent": "VertexERP-launcher"},
    )
    with abrir(pedido, timeout=20) as resposta:
        dados = json.loads(resposta.read().decode("utf-8"))

    # a versao vira nome de pasta e as partes viram endereco: so' o formato certo
    versao, sha256, partes = dados["versao"], dados["sha256"], dados["partes"]
    if not re.fullmatch(r"\d+(\.\d+)+", versao) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("ultima.json fora do formato")
    if not partes or partes != [
        f"VertexERP-{versao}.zip.{n:03d}" for n in range(1, len(partes) + 1)
    ]:
        raise ValueError("ultima.json com partes fora do formato")
    conferir_assinatura(versao, sha256, dados.get("assinatura"))
    return {
        "versao": versao,
        "urls": [f"{URL_ATUALIZACOES}/{parte}" for parte in partes],
        "sha256": sha256,
        "notas": (dados.get("notas") or "").strip(),
    }


def _buscar_github(abrir):
    pedido = urllib.request.Request(
        URL_ULTIMA_VERSAO,
        headers={"User-Agent": "VertexERP-launcher", "Accept": "application/vnd.github+json"},
    )
    with abrir(pedido, timeout=20) as resposta:
        dados = json.loads(resposta.read().decode("utf-8"))

    urls = {a["name"]: a["browser_download_url"] for a in dados.get("assets", [])}
    zips = [nome for nome in urls if nome.endswith(".zip")]
    if not zips or f"{zips[0]}.sha256" not in urls:
        return None

    def ler(nome):
        pedido = urllib.request.Request(urls[nome], headers={"User-Agent": "VertexERP-launcher"})
        with abrir(pedido, timeout=20) as resposta:
            return resposta.read().decode("ascii").strip()

    versao = dados["tag_name"].removeprefix("v")
    if not re.fullmatch(r"\d+(\.\d+)+", versao):
        raise ValueError("Release com versao fora do formato")
    sha256 = ler(f"{zips[0]}.sha256").split()[0].lower()
    assinatura = f"{zips[0]}.assinatura"
    conferir_assinatura(versao, sha256, ler(assinatura) if assinatura in urls else None)
    return {
        "versao": versao,
        "urls": [urls[zips[0]]],
        "sha256": sha256,
        "notas": (dados.get("body") or "").strip(),
    }


def _baixar(urls, destino, abrir=urllib.request.urlopen):
    """Baixa as partes, em ordem, num arquivo so'."""
    temporario = destino + ".parcial"
    with open(temporario, "wb") as arquivo:
        for url in urls:
            pedido = urllib.request.Request(url, headers={"User-Agent": "VertexERP-launcher"})
            with abrir(pedido, timeout=60) as resposta:
                shutil.copyfileobj(resposta, arquivo, 1024 * 1024)
    os.replace(temporario, destino)


def _sha256(caminho):
    soma = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            soma.update(bloco)
    return soma.hexdigest()


def preparar_pacote(base, release, abrir=urllib.request.urlopen):
    """Baixa, confere o sha256 e extrai. Devolve a pasta extraida (com o
    atualizar.ps1 e o programa novo dentro)."""
    pasta_atualizacoes = os.path.join(base, PASTA_ATUALIZACOES)
    os.makedirs(pasta_atualizacoes, exist_ok=True)
    versao = release["versao"]
    zip_destino = os.path.join(pasta_atualizacoes, f"VertexERP-{versao}.zip")
    pasta = os.path.join(pasta_atualizacoes, versao)

    _baixar(release["urls"], zip_destino, abrir)
    if _sha256(zip_destino) != release["sha256"]:
        os.remove(zip_destino)
        raise RuntimeError("O arquivo da atualizacao veio corrompido (sha256 nao confere).")

    if os.path.isdir(pasta):
        shutil.rmtree(pasta)
    with zipfile.ZipFile(zip_destino) as pacote:
        pacote.extractall(pasta)
    os.remove(zip_destino)

    if not os.path.exists(os.path.join(pasta, "atualizar.ps1")):
        raise RuntimeError("Pacote de atualizacao sem o atualizar.ps1.")

    # so' guarda as 2 ultimas versoes extraidas
    antigas = sorted(
        (p for p in os.listdir(pasta_atualizacoes)
         if os.path.isdir(os.path.join(pasta_atualizacoes, p)) and p != versao),
        key=_numeros,
    )
    for antiga in antigas[:-1]:
        shutil.rmtree(os.path.join(pasta_atualizacoes, antiga), ignore_errors=True)

    return pasta


def iniciar_instalacao(base, pasta):
    """Chama o atualizar.ps1 do pacote novo, solto do launcher (ele
    fecha o launcher no meio da troca)."""
    subprocess.Popen(
        [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-WindowStyle", "Hidden",
            "-File", os.path.join(pasta, "atualizar.ps1"),
            "-Raiz", base,
        ],
        cwd=pasta,
        creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )


def _adiada_hoje(base):
    try:
        with open(os.path.join(base, ARQUIVO_ADIADO), encoding="utf-8") as arquivo:
            return arquivo.read().strip() == date.today().isoformat()
    except OSError:
        return False


def verificar_uma_vez(base, perguntar, avisar_erro, buscar=buscar_ultima_versao,
                      preparar=preparar_pacote, instalar=iniciar_instalacao):
    """Uma rodada: devolve True se disparou a instalacao."""
    if _adiada_hoje(base):
        return False

    try:
        release = buscar()
    except Exception as erro:  # sem internet etc. -- tenta de novo depois
        _log(base, f"nao consegui consultar as atualizacoes: {erro}")
        return False

    local = versao_local(base)
    if not release or not eh_mais_nova(release["versao"], local):
        return False

    notas = release["notas"][:600]
    if not perguntar(release["versao"], notas):
        with open(os.path.join(base, ARQUIVO_ADIADO), "w", encoding="utf-8") as arquivo:
            arquivo.write(date.today().isoformat())
        _log(base, f"versao {release['versao']} adiada pela loja")
        return False

    try:
        _log(base, f"baixando versao {release['versao']} (instalada: {local})")
        pasta = preparar(base, release)
        instalar(base, pasta)
        _log(base, f"instalacao da {release['versao']} iniciada")
        return True
    except Exception as erro:
        _log(base, f"falha ao preparar a {release['versao']}: {erro}")
        avisar_erro(
            "Atualização do Vertex ERP",
            f"Não consegui baixar a atualização agora:\n\n{erro}\n\n"
            "O sistema continua funcionando normalmente. Tento de novo mais tarde.",
        )
        return False


def iniciar_verificacao(base, perguntar, avisar_erro):
    def laco():
        time.sleep(ESPERA_INICIAL_SEGUNDOS)
        while True:
            if verificar_uma_vez(base, perguntar, avisar_erro):
                return
            time.sleep(INTERVALO_SEGUNDOS)

    threading.Thread(target=laco, daemon=True).start()
