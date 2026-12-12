import os
import sys

from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, Request
from app.auth.dependencies import auditar_escrita, exigir_financeiro
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.pdv import router as pdv_router
from app.api.v1.contas_pagar import router as contas_pagar_router
from app.api.v1.contas_recorrentes import router as contas_recorrentes_router
from app.api.v1.categorias_despesa import (
    router as categorias_despesa_router,
)
from app.api.v1.centros_custo import (
    router as centros_custo_router,
)
from app.api.v1.plano_contas import (
    router as plano_contas_router,
)
from app.api.v1.extrato_bancario import (
    router as extrato_bancario_router,
)
from app.api.v1.perfis import (
    router as perfis_router,
)
from app.api.v1.auditoria import (
    router as auditoria_router,
)
from app.api.v1.movimento_caixa import router as movimento_caixa_router
from app.api.v1.caixa import router as caixa_router
from app.api.v1.vendas import router as vendas_router
from app.api.v1.produtos import router as produtos_router
from app.api.v1.categorias import router as categorias_router
from app.api.v1.marcas import router as marcas_router
from app.api.v1.clientes import router as clientes_router
from app.api.v1.users import router as users_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.estoque import router as estoque_router
from app.api.v1.financeiro import router as fiado_router
from app.api.v1.relatorios import router as relatorios_router
from app.api.v1.bi import router as bi_router
from app.api.v1.atualizacao import router as atualizacao_router
from app.api.v1.configuracoes import router as configuracoes_router
from app.api.v1.notificacoes import router as notificacoes_router
from app.api.v1.backup import router as backup_router
from app.api.v1.aprovacoes import router as aprovacoes_router
from app.api.v1.lojas import router as lojas_router
from app.api.v1.fornecedores import router as fornecedores_router
from app.api.v1.compras import router as compras_router
from app.api.v1.vitrine import router as vitrine_router
from app.services.aviso_vencimento_service import iniciar_verificacao_diaria
from app.services.backup_service import iniciar_aviso_backup
from app.services.whatsapp_lembrete_service import (
    iniciar_verificacao_diaria as iniciar_lembrete_whatsapp,
)

# /docs, /redoc e /openapi.json ficam desligados: mostram o mapa inteiro da
# API pra quem alcancar o servidor. Pra desenvolver, suba com VERTEX_DOCS=1.
_DOCS = os.getenv("VERTEX_DOCS") == "1"

app = FastAPI(
    title="Vertex ERP",
    description="Sistema ERP Empresarial",
    version="1.0.0",
    docs_url="/docs" if _DOCS else None,
    redoc_url="/redoc" if _DOCS else None,
    openapi_url="/openapi.json" if _DOCS else None,
)

# site da vitrine (outro dominio) lendo /vitrine direto do navegador --
# so' liga com VITRINE_ORIGENS no .env, e so' GET (as demais rotas exigem
# bearer token de qualquer jeito, sem cookie nenhum pra vazar).
if os.getenv("VITRINE_ORIGENS"):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in os.getenv("VITRINE_ORIGENS").split(",")],
        allow_methods=["GET"],
    )


@app.get("/")
def home():
    return {
        "sistema": "Vertex ERP",
        "status": "online"
    }


@app.exception_handler(Exception)
def handle_generic_exception(request: Request, exc: Exception):
    # Sempre deixa o traceback no backend_log.txt.
    import traceback

    print(f"\nERRO em {request.method} {request.url.path}:", file=sys.stderr)
    traceback.print_exception(type(exc), exc, exc.__traceback__)

    # Erro de regra de negocio = `raise Exception("mensagem")` (ou ValueError)
    # nos services: 400 com a mensagem, as telas mostram esse "detail".
    # Qualquer outro tipo (KeyError, erro do banco, bug) e' falha NOSSA: 500
    # com texto generico -- a mensagem interna (SQL, caminhos) nao sai daqui.
    if type(exc) in (Exception, ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    return JSONResponse(
        status_code=500,
        content={
            "detail": "Erro interno do servidor. Tente de novo; se continuar, "
                      "avise o suporte."
        },
    )


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(dashboard_router)
app.include_router(clientes_router, dependencies=[Depends(auditar_escrita)])
app.include_router(categorias_router, dependencies=[Depends(auditar_escrita)])
app.include_router(marcas_router, dependencies=[Depends(auditar_escrita)])
app.include_router(produtos_router, dependencies=[Depends(auditar_escrita)])
app.include_router(vendas_router)
app.include_router(caixa_router, dependencies=[Depends(auditar_escrita)])
app.include_router(movimento_caixa_router, dependencies=[Depends(auditar_escrita)])
app.include_router(contas_pagar_router)
app.include_router(contas_recorrentes_router)
app.include_router(categorias_despesa_router, dependencies=[Depends(exigir_financeiro), Depends(auditar_escrita)])
app.include_router(centros_custo_router, dependencies=[Depends(exigir_financeiro), Depends(auditar_escrita)])
app.include_router(plano_contas_router, dependencies=[Depends(exigir_financeiro), Depends(auditar_escrita)])
app.include_router(extrato_bancario_router)
app.include_router(perfis_router)
app.include_router(auditoria_router)
app.include_router(pdv_router)
app.include_router(estoque_router, dependencies=[Depends(auditar_escrita)])
app.include_router(fiado_router, dependencies=[Depends(auditar_escrita)])
app.include_router(relatorios_router)
app.include_router(bi_router)
app.include_router(atualizacao_router)
app.include_router(configuracoes_router)
app.include_router(notificacoes_router)
app.include_router(backup_router)
app.include_router(aprovacoes_router)
app.include_router(lojas_router)
app.include_router(fornecedores_router, dependencies=[Depends(auditar_escrita)])
app.include_router(compras_router, dependencies=[Depends(auditar_escrita)])
app.include_router(vitrine_router)

# Versao web do app do celular (iPhone pelo Safari, via Tailscale HTTPS):
# build do Flutter servido em /app, mesma origem da API. Empacotado vai
# em app_web/ ao lado do exe (ver .github/workflows/release.yml); em dev,
# mobile/build/web depois de `flutter build web --base-href /app/`.
APP_WEB_DIR = (
    os.path.join(os.path.dirname(sys.executable), "app_web")
    if getattr(sys, "frozen", False)
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobile", "build", "web")
)
if os.path.isdir(APP_WEB_DIR):
    app.mount("/app", StaticFiles(directory=APP_WEB_DIR, html=True), name="app_web")

# Quando empacotado com PyInstaller (--onefile), __file__ aponta pra dentro
# da pasta temporária de extração (sys._MEIPASS) — certo pra achar arquivos
# empacotados como alembic.ini/migrations (read-only).
ASSETS_DIR = getattr(
    sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))
)


@app.on_event("startup")
def preparar_banco():
    """Roda num banco novo (ou desatualizado) sem precisar de comando
    manual — essencial pra instalar o sistema numa máquina nova.

    A criação do primeiro usuário/loja é feita pela própria tela de
    "Comece Grátis" do frontend (telas/cadastro_inicial.py), não aqui —
    por isso essa função só cuida do schema do banco.
    """

    if os.getenv("DB_NAME", "").startswith("vertexerp_test"):
        return

    _rodar_migracoes()

    # aviso diario de "contas vencidas/vencendo amanha" (ver
    # app/services/aviso_vencimento_service.py) -- so faz sentido numa
    # instalacao de verdade rodando continuamente, nao em teste.
    iniciar_verificacao_diaria()

    # lembrete diario de fiado parado via WhatsApp (ver
    # app/services/whatsapp_lembrete_service.py) -- so manda de
    # verdade se a integracao estiver configurada e ligada.
    iniciar_lembrete_whatsapp()

    # push pros admins quando o backup automatico falha/para (ver
    # app/services/backup_service.py::iniciar_aviso_backup)
    iniciar_aviso_backup()


def _rodar_migracoes():
    config = Config(os.path.join(ASSETS_DIR, "alembic.ini"))
    config.set_main_option(
        "script_location", os.path.join(ASSETS_DIR, "migrations")
    )

    try:
        command.upgrade(config, "head")
    except Exception:
        # sys.stderr e' o backend_log.txt no build empacotado (ver
        # backend_entry.py) -- sem isso o backend saia com codigo 3
        # sem deixar nenhuma pista do motivo
        import traceback

        print(
            "\nERRO AO ATUALIZAR O BANCO DE DADOS (alembic upgrade head).\n"
            "Se a mensagem abaixo diz \"Can't locate revision\", o banco "
            "foi atualizado por uma versao MAIS NOVA do Vertex ERP do que "
            "esta: instale a versao mais recente (ou restaure um backup "
            "feito por esta versao).\n",
            file=sys.stderr,
        )
        traceback.print_exc()
        sys.stderr.flush()
        raise
