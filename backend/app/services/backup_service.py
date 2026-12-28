import ctypes
import ctypes.wintypes
import json
import os
import shutil
import subprocess
import threading
import time
import traceback
from datetime import datetime, timedelta

CREATE_NO_WINDOW = 0x08000000

# Escrito pelo launcher.py a cada tentativa de backup automatico (ver
# launcher.py::_loop_backup_diario) -- mesmo nome dos dois lados.
ARQUIVO_STATUS = "status_backup.json"

# O launcher faz backup na abertura e de hora em hora; passar disso sem
# nenhum arquivo novo significa que o automatico parou de rodar.
HORAS_SEM_BACKUP_PARA_ALERTA = 24


def _pasta_documentos():
    """Mesma resolucao de launcher.py::_pasta_documentos -- duplicada
    de proposito (launcher.py e' um script standalone, empacotado
    separado do backend, nao um pacote importavel daqui) pra ler/
    escrever na MESMA pasta que o backup automatico diario ja usa."""

    CSIDL_PERSONAL = 5
    SHGFP_TYPE_CURRENT = 0

    buffer = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)

    ctypes.windll.shell32.SHGetFolderPathW(
        None, CSIDL_PERSONAL, None, SHGFP_TYPE_CURRENT, buffer
    )

    return buffer.value


def _pasta_backups():
    caminho = os.path.join(_pasta_documentos(), "VertexERP", "Backups")
    os.makedirs(caminho, exist_ok=True)
    return caminho


def _caminho_pg_dump():
    """No instalador empacotado, o backend roda como subprocesso do
    launcher (ver launcher.py::ambiente_para_subprocessos), que injeta
    VERTEXERP_INSTALL_DIR -- o Postgres portatil fica em
    <instalacao>/postgres-portable/bin/. Em dev (sem instalador), cai
    pro pg_dump do PATH (Postgres instalado normalmente na maquina)."""

    instalacao = os.getenv("VERTEXERP_INSTALL_DIR")

    if instalacao:
        caminho_portatil = os.path.join(
            instalacao, "postgres-portable", "bin", "pg_dump.exe"
        )
        if os.path.exists(caminho_portatil):
            return caminho_portatil

    return "pg_dump"


# lida do .env pelo launcher a cada backup automatico (launcher.py::_ler_env)
CHAVE_COPIA = "VERTEXERP_BACKUP_EXTRA"
# pasta propria: a limpeza do launcher apaga os .sql antigos da pasta da
# copia, e nao pode alcancar arquivos que ja' eram da pessoa
NOME_PASTA_COPIA = "Backup Vertex"


def _caminho_env():
    """None sem o launcher (dev), onde nao ha' copia automatica."""
    raiz = os.getenv("VERTEXERP_INSTALL_DIR")
    return os.path.join(raiz, ".env") if raiz else None


def _pasta_copia():
    caminho = _caminho_env()
    if not caminho or not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            if linha.strip().startswith(f"{CHAVE_COPIA}="):
                return linha.split("=", 1)[1].strip() or None
    return None


def _gravar_pasta_copia(pasta):
    """Troca so' a linha da copia. O .env tem a senha do banco: grava ao lado
    e substitui, pra uma queda de energia nunca deixar o arquivo pela metade."""
    caminho = _caminho_env()
    with open(caminho, encoding="utf-8", newline="") as arquivo:
        linhas = arquivo.read().splitlines()
    linhas = [x for x in linhas if not x.strip().startswith(f"{CHAVE_COPIA}=")]
    linhas.append(f"{CHAVE_COPIA}={pasta}")
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(temporario, caminho)


def _dentro(pasta, de):
    pasta, de = (os.path.normcase(os.path.realpath(p)) for p in (pasta, de))
    return pasta == de or pasta.startswith(os.path.join(de, ""))


_RODAPE_DUMP = b"PostgreSQL database dump complete"


def validar_dump(caminho):
    """Mesma checagem de launcher.py::_validar_dump (duplicada pelo
    mesmo motivo de _pasta_documentos): arquivo nao vazio e com o
    rodape que o pg_dump so escreve quando termina de verdade."""

    tamanho = os.path.getsize(caminho)

    if tamanho == 0:
        raise Exception("pg_dump gerou um arquivo vazio.")

    with open(caminho, "rb") as arquivo:
        arquivo.seek(max(0, tamanho - 4096))
        final = arquivo.read()

    if _RODAPE_DUMP not in final:
        raise Exception(
            "O arquivo de backup ficou incompleto (sem o rodape do "
            "pg_dump) e foi descartado."
        )


class BackupService:

    @staticmethod
    def pasta_backups():
        return _pasta_backups()

    @staticmethod
    def listar():

        pasta = _pasta_backups()

        arquivos = []

        for nome in os.listdir(pasta):

            if not nome.endswith(".sql"):
                continue

            caminho = os.path.join(pasta, nome)
            info = os.stat(caminho)

            arquivos.append({
                "nome": nome,
                "tamanho_bytes": info.st_size,
                "criado_em": datetime.fromtimestamp(info.st_mtime),
            })

        return sorted(arquivos, key=lambda a: a["criado_em"], reverse=True)

    @staticmethod
    def _ler_status():
        """None quando o arquivo nao existe -- backend rodando sem o
        launcher (dev), onde nao ha backup automatico nenhum."""

        caminho = os.path.join(_pasta_backups(), ARQUIVO_STATUS)

        try:
            with open(caminho, encoding="utf-8") as arquivo:
                return json.load(arquivo)
        except (OSError, ValueError):
            return None

    @staticmethod
    def alerta(itens, status, agora=None):
        """Mensagem pro admin quando o backup nao esta protegendo a loja
        direito, ou None se esta tudo certo. Ordem = gravidade: falha
        total primeiro, depois backup parado, depois so' a copia fora
        do PC -- que parece detalhe, mas foi a falta dela que fez a
        loja perder tudo quando o PC-Servidor foi formatado (issue #4)."""

        agora = agora or datetime.now()
        status = status or {}

        if status.get("erro"):
            return f"O último backup automático falhou: {status['erro']}"

        if not itens:
            return "Nenhum backup do banco de dados foi encontrado."

        horas = (agora - itens[0]["criado_em"]) / timedelta(hours=1)
        if horas > HORAS_SEM_BACKUP_PARA_ALERTA:
            dias = int(horas // 24)
            return (
                f"O último backup foi há {dias} dia(s). "
                "O backup automático pode ter parado."
            )

        if not status:
            return None

        if status.get("erro_copia_externa"):
            return (
                "O backup foi salvo neste PC, mas a cópia para "
                f"{status.get('copia_externa')} falhou: "
                f"{status['erro_copia_externa']}"
            )

        if not status.get("copia_externa"):
            return (
                "Os backups estão guardados só neste PC. Se ele "
                "estragar, os dados se perdem. No computador principal, "
                "escolha uma pasta do OneDrive ou Google Drive em "
                "Configurações > Backup."
            )

        return None

    @staticmethod
    def resumo():
        itens = BackupService.listar()
        status = BackupService._ler_status()

        return {
            "itens": itens,
            "pasta": _pasta_backups(),
            "copia_externa": (status or {}).get("copia_externa"),
            "alerta": BackupService.alerta(itens, status),
        }

    @staticmethod
    def _anotar_copia(pasta, erro=None):
        status = BackupService._ler_status() or {"erro": None}
        status.update(copia_externa=pasta, erro_copia_externa=erro)
        try:
            with open(os.path.join(_pasta_backups(), ARQUIVO_STATUS), "w", encoding="utf-8") as arquivo:
                json.dump(status, arquivo, ensure_ascii=False)
        except OSError:
            pass  # o proximo backup automatico grava de novo

    @staticmethod
    def definir_copia(escolhida):
        """Passa a copiar cada backup pra pasta escolhida. Ja' faz o primeiro:
        so' vale se a copia deu certo."""
        if not _caminho_env() or not os.path.exists(_caminho_env()):
            raise Exception("A cópia automática só funciona no Vertex instalado.")
        escolhida = escolhida.strip()
        # quebra de linha viraria outra configuracao dentro do .env
        if any(ord(c) < 32 for c in escolhida) or not os.path.isabs(escolhida):
            raise Exception("Essa pasta não é válida. Escolha outra.")
        if not os.path.isdir(escolhida):
            raise Exception("Não encontrei essa pasta neste computador.")
        escolhida = os.path.normpath(escolhida)
        if _dentro(escolhida, _pasta_backups()) or _dentro(escolhida, os.path.dirname(_caminho_env())):
            raise Exception(
                "Essa pasta já é do próprio Vertex. Escolha uma do OneDrive, "
                "do Google Drive ou de um pendrive."
            )
        atual = _pasta_copia()
        if os.path.basename(escolhida).lower() == NOME_PASTA_COPIA.lower() or (
            atual and os.path.normcase(os.path.normpath(atual)) == os.path.normcase(escolhida)
        ):
            pasta = escolhida
        else:
            pasta = os.path.join(escolhida, NOME_PASTA_COPIA)

        feito = BackupService._gerar()
        try:
            BackupService._copiar(feito["nome"], pasta)
        except OSError as erro:
            raise Exception(f"Não consegui gravar nessa pasta: {erro.strerror or erro}")
        _gravar_pasta_copia(pasta)
        BackupService._anotar_copia(pasta)

    @staticmethod
    def _copiar(nome, pasta):
        os.makedirs(pasta, exist_ok=True)
        shutil.copy2(os.path.join(_pasta_backups(), nome), os.path.join(pasta, nome))

    @staticmethod
    def criar_manual():
        """Backup na hora, tambem na pasta da copia. A copia que falha vira
        aviso: o backup deste PC ja' deu certo."""
        feito = BackupService._gerar()
        pasta = _pasta_copia()
        if pasta:
            try:
                BackupService._copiar(feito["nome"], pasta)
                BackupService._anotar_copia(pasta)
            except OSError as erro:
                BackupService._anotar_copia(pasta, str(erro))
        return feito

    @staticmethod
    def _gerar():
        """pg_dump direto (protocolo Postgres, nao passa pelo
        SQLAlchemy) -- mesmo comando que launcher.py::_fazer_backup
        roda automaticamente de hora em hora, so' que disparado na hora pelo
        usuario em vez de pelo timer."""

        pasta = _pasta_backups()

        agora = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        nome_arquivo = f"vertexerp_{agora}.sql"
        caminho = os.path.join(pasta, nome_arquivo)

        ambiente = os.environ.copy()
        ambiente["PGPASSWORD"] = os.getenv("DB_PASSWORD", "")

        # .tmp + validacao + rename -- mesmo motivo de
        # launcher.py::_fazer_backup: um dump cortado no meio nunca
        # pode aparecer na pasta como se fosse um backup bom
        temporario = caminho + ".tmp"

        try:
            resultado = subprocess.run(
                [
                    _caminho_pg_dump(),
                    "-h", os.getenv("DB_HOST", "127.0.0.1"),
                    "-p", os.getenv("DB_PORT", "5432"),
                    "-U", os.getenv("DB_USER", "postgres"),
                    "-F", "p",
                    "-f", temporario,
                    os.getenv("DB_NAME", "vertexerp"),
                ],
                capture_output=True,
                text=True,
                env=ambiente,
                creationflags=CREATE_NO_WINDOW,
            )

            if resultado.returncode != 0:
                raise Exception(f"pg_dump falhou: {resultado.stderr}")

            validar_dump(temporario)
            os.replace(temporario, caminho)

        finally:
            if os.path.exists(temporario):
                os.remove(temporario)

        info = os.stat(caminho)

        return {
            "nome": nome_arquivo,
            "tamanho_bytes": info.st_size,
            "criado_em": datetime.fromtimestamp(info.st_mtime),
        }


# ==========================================
# AVISO NO CELULAR -- a faixa amarela do desktop so' aparece pra admin
# logado no desktop; o PC-Servidor passa dias sem ninguem logado, e foi
# assim que a loja ficou 3 semanas sem backup sem ninguem saber.
# ==========================================

_INTERVALO_CHECAGEM_SEGUNDOS = 60 * 60

# mesmo alerta persistindo: repete no maximo 1x por dia (senao vira
# ruido que o dono aprende a ignorar)
_REPETIR_MESMO_AVISO = timedelta(hours=24)


def deve_avisar(alerta, ultimo_alerta, ultimo_envio, agora):
    if not alerta:
        return False

    if alerta != ultimo_alerta or ultimo_envio is None:
        return True

    return agora - ultimo_envio >= _REPETIR_MESMO_AVISO


def _loop_aviso_backup():
    from app.database.session import SessionLocal
    from app.services.notificacao_service import NotificacaoService

    ultimo_alerta = None
    ultimo_envio = None

    while True:
        # primeira checagem so' depois de 1h: da tempo do backup que o
        # launcher faz na abertura terminar e gravar o status
        time.sleep(_INTERVALO_CHECAGEM_SEGUNDOS)

        try:
            resumo = BackupService.resumo()
            alerta = resumo["alerta"]
            agora = datetime.now()

            if deve_avisar(alerta, ultimo_alerta, ultimo_envio, agora):
                db = SessionLocal()
                try:
                    NotificacaoService.enviar_para_admins(
                        db, "Backup com problema", alerta
                    )
                finally:
                    db.close()

                ultimo_envio = agora

            ultimo_alerta = alerta

        except Exception:
            traceback.print_exc()


def iniciar_aviso_backup():
    """Chamado no startup (ver main.py). So' roda na instalacao de
    verdade (backend subido pelo launcher, que e' quem faz o backup
    automatico) -- em dev nao ha backup nenhum pra vigiar."""

    if not os.getenv("VERTEXERP_INSTALL_DIR"):
        return

    threading.Thread(target=_loop_aviso_backup, daemon=True).start()
