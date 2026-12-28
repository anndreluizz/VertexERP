import base64

from sqlalchemy.orm import Session

from app.models.configuracao import Configuracao
from app.repositories.configuracao_repository import ConfiguracaoRepository
from app.schemas.configuracao import ConfiguracaoUpdate
from app.services import licenca_service


class ConfiguracaoService:

    @staticmethod
    def buscar(db: Session):

        configuracao = ConfiguracaoRepository.buscar(db)

        if not configuracao:
            configuracao = ConfiguracaoRepository.criar(
                db,
                Configuracao()
            )

        return configuracao

    @staticmethod
    def atualizar(db: Session, dados: ConfiguracaoUpdate, por_usuario=None):

        configuracao = ConfiguracaoService.buscar(db)

        campos = dados.model_dump(exclude_unset=True, exclude={"logo_base64"})

        ligando_2fa_admin = (
            campos.get("exigir_2fa_admin") is True
            and not configuracao.exigir_2fa_admin
        )

        mudou_nome = campos.get("nome_loja", configuracao.nome_loja) != configuracao.nome_loja

        for campo, valor in campos.items():
            setattr(configuracao, campo, valor)

        if ligando_2fa_admin:
            try:
                ConfiguracaoService._provar_email_funcionando(
                    db, configuracao, por_usuario
                )
            except Exception:
                # nao deixa a flag ligada (nem os outros campos desta
                # chamada) pela metade: volta tudo antes de avisar
                db.rollback()
                raise

        # mesmo padrao do Cliente.foto_base64: so troca o logo se veio
        # um valor de verdade, senao mantem o que ja estava salvo
        if dados.logo_base64:
            configuracao.logo = base64.b64decode(dados.logo_base64)

        configuracao = ConfiguracaoRepository.atualizar(db, configuracao)
        if mudou_nome:
            licenca_service.conferir_agora()
        return configuracao

    @staticmethod
    def _provar_email_funcionando(db: Session, configuracao, por_usuario):
        """Exigir 2FA de admin so' liga se o e-mail de verdade chega:
        manda um e-mail de teste pro admin que esta ligando. Import
        local porque EmailService importa este modulo."""

        from app.services.email_service import EmailService

        if (
            not configuracao.smtp_ativo
            or not configuracao.smtp_host
            or not configuracao.smtp_usuario
            or not configuracao.smtp_senha
        ):
            raise Exception(
                "Para exigir 2FA dos administradores, configure e ligue "
                "o e-mail (SMTP) primeiro: o código é enviado por e-mail."
            )

        destino = getattr(por_usuario, "email", None)

        enviado, erro = EmailService.enviar_email(
            db,
            destino,
            "Teste - 2FA obrigatório - Vertex ERP",
            (
                "Este é um e-mail de teste do Vertex ERP. Se você o "
                "recebeu, o envio do código de verificação funciona e "
                "o 2FA obrigatório para administradores foi ligado."
            ),
        )

        if not enviado:
            raise Exception(
                "Não foi possível enviar o e-mail de teste "
                f"({erro}). O 2FA obrigatório não foi ligado, para não "
                "trancar os administradores fora do sistema."
            )
