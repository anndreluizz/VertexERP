"""O PC-servidor tem o backend na própria máquina, então nunca precisa
digitar IP: se o sistema ainda não respondeu, é porque está ligando."""

import os
import subprocess
import sys
from urllib.parse import urlparse

from services import api, tls_confianca


def raiz_servidor():
    """Pasta da instalação, ou None num terminal (só o frontend) ou
    rodando do código-fonte."""
    if not getattr(sys, "frozen", False):
        return None
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))
    if os.path.isdir(os.path.join(raiz, "VertexERP-Backend")):
        return raiz
    return None


def usando_este_pc():
    return tls_confianca.eh_endereco_local(urlparse(api.URL).hostname)


def abriu_pelo_launcher():
    # só o launcher define essa variável (ver ambiente_para_subprocessos)
    return bool(os.getenv("VERTEXERP_INSTALL_DIR"))


def abrir_launcher(raiz):
    """A janela foi aberta direto pelo VertexERP-Frontend.exe: quem liga o
    banco e o backend é o VertexERP.exe. Devolve False se não deu."""
    # sem as variáveis internas do PyInstaller, que travam o outro .exe
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("_PYI_")}
    try:
        subprocess.Popen(
            [os.path.join(raiz, "VertexERP.exe")], cwd=raiz, env=ambiente
        )
    except OSError:
        return False
    return True
