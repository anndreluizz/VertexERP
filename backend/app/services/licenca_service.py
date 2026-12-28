"""Mensalidade do Vertex.

O servidor de licencas assina (Ed25519) um token dizendo ate' que dia a
loja esta' paga. Aqui so' se confere a assinatura e a data: sem internet a
loja continua vendendo ate' o vencimento + DIAS_ATRASO.

Vencida: avisa por DIAS_ATRASO dias e depois recusa SO' venda nova.
Consultar, receber fiado, fechar caixa, relatorio e backup nunca travam.

Com URL_SERVIDOR ou CHAVE_PUBLICA vazias a cobranca fica desligada.
"""
import base64
import json
import os
import sys
import threading
import uuid
from datetime import date, datetime, timedelta

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.configuracao import Configuracao
from app.models.licenca import Licenca
from app.models.user import User

# Constantes, e nao .env, pra loja nao apontar pra outro servidor editando um arquivo.
URL_SERVIDOR = "https://assinatura.vertexerp.workers.dev"
CHAVE_PUBLICA = "tyhQrw9JRsid9T3g6e8FKPrFBg9oYtPScsqBIBPvuWw="  # base64 dos 32 bytes

DIAS_TESTE = 30
DIAS_ATRASO = 10
DIAS_AVISO_ANTES = 5

_INTERVALO_SEGUNDOS = 6 * 60 * 60
# esperando pagamento (boleto demora, e o cliente pode pagar pelo e-mail)
_INTERVALO_ESPERANDO_SEGUNDOS = 15 * 60
_ESPERA_DEPOIS_DE_ASSINAR = timedelta(days=4)
_assinou_em: datetime | None = None
_acordar = threading.Event()
_TIMEOUT = 15


def _base64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _versao_instalada() -> dict:
    """{"versao": ...} pro suporte saber que loja nao atualizou; {} em dev."""
    raiz = os.getenv("VERTEXERP_INSTALL_DIR")
    if not raiz:
        return {}
    try:
        with open(os.path.join(raiz, "versao.txt"), encoding="utf-8-sig") as arquivo:
            versao = arquivo.read().strip()
    except (OSError, ValueError):
        return {}
    return {"versao": versao} if versao else {}


def _tem_conta(db: Session) -> bool:
    return db.query(User.id).first() is not None


def _nome_da_loja(db: Session) -> dict:
    """{"loja": ...} pra quem da' suporte reconhecer a loja; {} sem nome."""
    nome = db.query(Configuracao.nome_loja).order_by(Configuracao.id).limit(1).scalar()
    nome = " ".join((nome or "").split())[:80]
    return {"loja": nome} if nome else {}


def _email_da_conta(db: Session) -> dict:
    """{"email": ...} do administrador mais antigo: quem responde pela loja."""
    email = db.query(User.email).filter(
        User.admin.is_(True), User.ativo.is_(True),
    ).order_by(User.id).limit(1).scalar()
    return {"email": email} if email else {}


def _data(d: date) -> str:
    return d.strftime("%d/%m/%Y")


class LicencaService:

    @staticmethod
    def ligada() -> bool:
        return bool(URL_SERVIDOR and CHAVE_PUBLICA)

    @staticmethod
    def obter(db: Session) -> Licenca:
        licenca = db.get(Licenca, 1)
        if licenca is None:
            licenca = Licenca(
                id=1, instalacao_id=str(uuid.uuid4()),
                inicio_teste=date.today(),
            )
            db.add(licenca)
            db.commit()
        return licenca

    @staticmethod
    def comecar_teste(db: Session) -> None:
        """Primeira conta criada: o periodo gratis conta daqui, e nao do dia
        em que o programa foi instalado."""
        licenca = LicencaService.obter(db)
        if licenca.token is None:  # com token, quem manda e' o servidor
            licenca.inicio_teste = date.today()
            licenca.ultima_data = None
            db.commit()
        conferir_agora()

    @staticmethod
    def _hoje(licenca: Licenca, hoje: date | None = None) -> date:
        """Data do PC, sem voltar pra antes da maior data ja' vista."""
        hoje = hoje or date.today()
        return max(hoje, licenca.ultima_data) if licenca.ultima_data else hoje

    @staticmethod
    def registrar_data(db: Session, hoje: date | None = None) -> None:
        licenca = LicencaService.obter(db)
        visto = LicencaService._hoje(licenca, hoje)
        if visto != licenca.ultima_data:
            licenca.ultima_data = visto
            db.commit()

    @staticmethod
    def ler_token(token: str | None, instalacao_id: str) -> dict | None:
        """Conteudo do token, ou None se a assinatura nao confere ou se ele
        e' de outra instalacao."""
        if not token:
            return None
        try:
            corpo, assinatura = token.split(".")
            chave = Ed25519PublicKey.from_public_bytes(base64.b64decode(CHAVE_PUBLICA))
            chave.verify(_base64url(assinatura), corpo.encode())
            dados = json.loads(_base64url(corpo))
            if dados["instalacao"] != instalacao_id:
                return None
            return {
                "plano": str(dados["plano"]),
                "pago_ate": date.fromisoformat(dados["pago_ate"]),
                "emitido_em": date.fromisoformat(dados["emitido_em"]),
                "renova": dados.get("renova"),
            }
        except (ValueError, KeyError, TypeError, InvalidSignature):
            return None

    @staticmethod
    def situacao(db: Session, hoje: date | None = None) -> dict:
        def resposta(situacao, **extra):
            return {
                "situacao": situacao, "plano": None, "renova": None, "vence_em": None,
                "limita_em": None, "pode_vender": True, "aviso": None, "codigo": None, **extra,
            }

        if not LicencaService.ligada():
            return resposta("DESLIGADA")

        licenca = LicencaService.obter(db)
        hoje = LicencaService._hoje(licenca, hoje)
        dados = LicencaService.ler_token(licenca.token, licenca.instalacao_id)
        if dados and dados["plano"] == "VITALICIO":
            return resposta("ISENTA", plano="VITALICIO", codigo=licenca.instalacao_id)
        if dados:
            plano, vence = dados["plano"], dados["pago_ate"]
            # relogio atrasado nao estica o prazo pra antes da ultima conferencia
            hoje = max(hoje, dados["emitido_em"])
        else:
            plano, vence = "TESTE", licenca.inicio_teste + timedelta(days=DIAS_TESTE)

        limita = vence + timedelta(days=DIAS_ATRASO)
        teste = plano == "TESTE"
        comum = {
            "plano": plano, "renova": dados["renova"] if dados else None,
            "vence_em": vence, "limita_em": limita,
            "codigo": licenca.instalacao_id,
        }

        if hoje > limita:
            return resposta(
                "LIMITADA", **comum, pode_vender=False,
                aviso=f"{'Seu período grátis terminou' if teste else 'Sua assinatura venceu'}. "
                      "Para voltar a vender, escolha um plano. "
                      "Seus dados estão guardados.",
            )
        if hoje > vence:
            motivo = "O período grátis terminou" if teste else "A mensalidade venceu"
            return resposta(
                "ATRASADA", **comum,
                aviso=f"{motivo} em {_data(vence)}. Novas vendas ficam "
                      f"bloqueadas depois de {_data(limita)}.",
            )

        aviso = None
        if (vence - hoje).days <= DIAS_AVISO_ANTES:
            aviso = (
                f"O período grátis termina em {_data(vence)}."
                if teste else f"A mensalidade vence em {_data(vence)}."
                if comum["renova"]
                else f"Seu ano pago em 12x termina em {_data(vence)}. Escolha um plano para continuar."
                if plano == "PARCELADO" else f"Sua assinatura foi cancelada e vale até {_data(vence)}."
            )
        return resposta("TESTE" if teste else "ATIVA", **comum, aviso=aviso)

    @staticmethod
    def dias_gratis(db: Session, hoje: date | None = None) -> int | None:
        """Dias que faltam do periodo gratis (None fora dele)."""
        if LicencaService.ligada() and not _tem_conta(db):
            return DIAS_TESTE
        situacao = LicencaService.situacao(db, hoje)
        if situacao["situacao"] != "TESTE":
            return None
        hoje = LicencaService._hoje(LicencaService.obter(db), hoje)
        return max(0, (situacao["vence_em"] - hoje).days)

    @staticmethod
    def _chamar(caminho: str, dados: dict) -> dict:
        if not LicencaService.ligada():
            raise Exception("A assinatura ainda não está disponível.")
        try:
            r = requests.post(f"{URL_SERVIDOR}{caminho}", json=dados, timeout=_TIMEOUT)
            corpo = r.json()
        except (requests.RequestException, ValueError):
            raise Exception(
                "Não foi possível falar com o servidor de assinaturas. "
                "Confira a internet e tente de novo."
            )
        if r.status_code != 200 or not isinstance(corpo, dict):
            erro = corpo.get("erro") if isinstance(corpo, dict) else None
            raise Exception(erro or "O servidor de assinaturas não respondeu como esperado.")
        return corpo

    @staticmethod
    def verificar(db: Session) -> dict:
        """Busca o token novo. Resposta invalida nao apaga o que vale."""
        licenca = LicencaService.obter(db)
        corpo = LicencaService._chamar(
            "/v1/licenca",
            {"instalacao": licenca.instalacao_id, **_versao_instalada(),
             **_nome_da_loja(db), **_email_da_conta(db)},
        )
        token = corpo.get("token")
        dados = LicencaService.ler_token(token, licenca.instalacao_id)
        if dados is None:
            raise Exception("A resposta do servidor de assinaturas não é válida.")
        licenca.token = token
        # destrava a loja cujo relogio ja' esteve adiantado por engano
        licenca.ultima_data = dados["emitido_em"]
        db.commit()
        return LicencaService.situacao(db)

    @staticmethod
    def planos() -> dict:
        return LicencaService._chamar("/v1/planos", {})

    @staticmethod
    def trocar(db: Session, plano: str) -> dict:
        """O que ja' foi pago continua valendo; o plano novo comeca depois."""
        licenca = LicencaService.obter(db)
        LicencaService._chamar(
            "/v1/trocar", {"instalacao": licenca.instalacao_id, "plano": plano}
        )
        return LicencaService.verificar(db)

    @staticmethod
    def cancelar(db: Session) -> dict:
        """Para as proximas cobrancas. A loja usa ate' o fim do que pagou."""
        licenca = LicencaService.obter(db)
        LicencaService._chamar("/v1/cancelar", {"instalacao": licenca.instalacao_id})
        return LicencaService.verificar(db)

    @staticmethod
    def assinar(db: Session, dados) -> str:
        licenca = LicencaService.obter(db)
        corpo = LicencaService._chamar("/v1/assinar", {
            "instalacao": licenca.instalacao_id,
            "plano": dados.plano.value,
            "nome": dados.nome.strip(),
            "cpf_cnpj": "".join(c for c in dados.cpf_cnpj if c.isalnum()),
            "email": dados.email.strip(),
        })
        url = corpo.get("url")
        # a tela abre esse endereco no navegador
        if not isinstance(url, str) or not url.startswith("https://"):
            raise Exception("A resposta do servidor de assinaturas não é válida.")
        global _assinou_em
        _assinou_em = datetime.now()
        _acordar.set()
        return url


def _intervalo(situacao: str | None, agora: datetime | None = None) -> int:
    """Confere mais vezes enquanto ha' pagamento a caminho."""
    agora = agora or datetime.now()
    esperando = _assinou_em is not None and agora - _assinou_em < _ESPERA_DEPOIS_DE_ASSINAR
    if esperando or situacao in ("ATRASADA", "LIMITADA"):
        return _INTERVALO_ESPERANDO_SEGUNDOS
    return _INTERVALO_SEGUNDOS


def _conferir(db: Session) -> str | None:
    # o servidor conta o periodo gratis do primeiro contato: sem conta criada
    # a loja ainda nao comecou a usar
    if not _tem_conta(db):
        return None
    LicencaService.registrar_data(db)
    situacao = LicencaService.situacao(db)["situacao"]
    try:
        return LicencaService.verificar(db)["situacao"]
    except Exception as erro:
        # sem internet: vale o ultimo token, tenta de novo depois
        print(f"licenca: {erro}", file=sys.stderr)
        return situacao


def _loop() -> None:
    while True:
        # antes de conferir: um aviso que chegue no meio nao se perde
        _acordar.clear()
        db = SessionLocal()
        situacao = None
        try:
            situacao = _conferir(db)
        except Exception as erro:
            print(f"licenca: {erro}", file=sys.stderr)
        finally:
            db.close()
        _acordar.wait(_intervalo(situacao))


def conferir_agora() -> None:
    """Acorda a conferencia sem fazer quem chamou esperar a internet."""
    _acordar.set()


def iniciar_verificacao_licenca() -> None:
    if LicencaService.ligada():
        threading.Thread(target=_loop, daemon=True).start()
