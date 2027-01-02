import threading
import time
import traceback
from datetime import date, datetime, time as hora, timedelta

from sqlalchemy import func

from app.database.session import SessionLocal
from app.enums.status_conta_pagar import StatusContaPagar
from app.models.conta_pagar import ContaPagar
from app.models.notificacao import Notificacao
from app.services.bi_service import DIAS_PRA_COBRAR, BiService
from app.services.notificacao_service import NotificacaoService, moeda

# hora do aviso diario -- antes era "24h depois do backend ligar", o
# que caia em qualquer hora (ou antes de lancarem as contas do dia)
_HORA_AVISO = 8
# quantos nomes de conta cabem no corpo da notificacao
_MAX_NOMES = 3
_TITULO_FIADO = "Fiado atrasado"
_DIAS_ENTRE_AVISOS_FIADO = 7


def segundos_ate_proximo_aviso(agora: datetime) -> float:
    proximo = agora.replace(hour=_HORA_AVISO, minute=0, second=0, microsecond=0)
    if proximo <= agora:
        proximo += timedelta(days=1)
    return (proximo - agora).total_seconds()


def verificar_vencimentos_e_notificar(db) -> None:
    """Um push resumido (nao um por despesa, pra nao floodar o
    gerente) quando ha contas vencidas, vencendo hoje ou amanha. Pensada pra
    rodar uma vez por dia (ver iniciar_verificacao_diaria)."""

    # contas fixas do mes: cria aqui tambem, pra elas entrarem no aviso
    # mesmo que ninguem tenha aberto Contas a Pagar ainda
    from app.services.conta_recorrente_service import ContaRecorrenteService

    ContaRecorrenteService.gerar_pendentes(db)

    hoje = date.today()
    amanha = hoje + timedelta(days=1)

    dia = func.date(ContaPagar.data_vencimento)
    avisos = [
        (dia < hoje, "Contas vencidas", "vencida(s)"),
        (dia == hoje, "Contas vencendo hoje", "vencendo hoje"),
        (dia == amanha, "Contas vencendo amanhã", "vencendo amanhã"),
    ]

    for filtro, titulo, texto in avisos:
        contas = (
            db.query(ContaPagar)
            .filter(ContaPagar.status == StatusContaPagar.PENDENTE.value, filtro)
            .order_by(ContaPagar.data_vencimento)
            .all()
        )

        if contas:
            valor = sum(c.valor for c in contas)
            nomes = [c.descricao or "Despesa" for c in contas[:_MAX_NOMES]]
            if len(contas) > _MAX_NOMES:
                nomes.append(f"e mais {len(contas) - _MAX_NOMES}")
            NotificacaoService.enviar_para_admins(
                db,
                titulo,
                f"{len(contas)} conta(s) {texto} — {moeda(float(valor))}: "
                + ", ".join(nomes),
            )

    # luz e parecidas: valor copiado do mes anterior que ninguem confirmou
    a_confirmar = (
        db.query(func.count(ContaPagar.id))
        .filter(
            ContaPagar.status == StatusContaPagar.PENDENTE.value,
            ContaPagar.valor_a_confirmar.is_(True),
        )
        .scalar()
    )

    if a_confirmar:
        NotificacaoService.enviar_para_admins(
            db,
            "Contas com valor a confirmar",
            f"{a_confirmar} conta(s) fixa(s) com o valor do mês passado. "
            "Quando a fatura chegar, corrija o valor em Contas a Pagar.",
        )

    _avisar_fiado_atrasado(db, hoje)


def _avisar_fiado_atrasado(db, hoje: date) -> None:
    """No maximo uma vez por semana, sem nome de cliente: o aviso aparece
    na tela de bloqueio do celular (CDC art. 42: nao expor o devedor)."""

    # compara por dia: o aviso das 8h nao pode pular a semana por segundos
    desde = datetime.combine(
        hoje - timedelta(days=_DIAS_ENTRE_AVISOS_FIADO - 1), hora.min
    )
    ja_avisou = (
        db.query(Notificacao.id)
        .filter(Notificacao.titulo == _TITULO_FIADO, Notificacao.criado_em >= desde)
        .first()
    )
    if ja_avisou:
        return

    atrasados = BiService._fiado(db, datetime.now())["atrasados"]
    n = atrasados["clientes"]
    if not n:
        return

    NotificacaoService.enviar_para_admins(
        db,
        _TITULO_FIADO,
        f"{n} cliente{'s' if n > 1 else ''} há mais de {DIAS_PRA_COBRAR} dias "
        f"sem pagar, {moeda(float(atrasados['total']))}. "
        f"Veja quem {'são' if n > 1 else 'é'} no Início do computador.",
    )


def _verificar() -> None:
    db = SessionLocal()
    try:
        verificar_vencimentos_e_notificar(db)
    except Exception:
        # aviso e complemento -- uma falha aqui (banco fora do ar
        # num instante, Firebase indisponivel etc.) nao pode
        # derrubar a thread nem o backend.
        traceback.print_exc()
    finally:
        db.close()


def _loop() -> None:
    # ligou depois das 8h (PC ligado tarde, backend reiniciado): avisa
    # ja, senao o dia passaria sem aviso
    if datetime.now().hour >= _HORA_AVISO:
        _verificar()

    while True:
        time.sleep(segundos_ate_proximo_aviso(datetime.now()))
        _verificar()


def iniciar_verificacao_diaria() -> None:
    """Chamado uma vez no startup do FastAPI (ver main.py) -- checa
    todo dia as 8h (e na hora, se ligar depois das 8h) numa
    thread em segundo plano (daemon: nao impede o processo de encerrar
    normalmente)."""

    threading.Thread(target=_loop, daemon=True).start()
