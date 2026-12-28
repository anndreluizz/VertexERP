from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.hash import gerar_hash, validar_senha_nova, verificar_hash
from app.models.device_token import DeviceToken
from app.models.notificacao import Notificacao
from app.models.user import User
from app.models.loja import Loja
from app.models.perfil import Perfil
from app.models.refresh_token import RefreshToken
from app.schemas.user import UserCreate
from app.repositories.user_repository import UserRepository
from app.services.licenca_service import LicencaService


def _revogar_sessoes(db: Session, usuario_id: int, exceto_id: int | None = None) -> None:
    """Senha trocada = sessoes antigas (refresh token de 90 dias,
    ex.: celular perdido/roubado) deixam de valer -- sem isso quem
    tinha a sessao continuava entrando mesmo depois da troca.
    exceto_id: a sessao de quem acabou de trocar a propria senha continua."""

    consulta = db.query(RefreshToken).filter(
        RefreshToken.usuario_id == usuario_id,
        RefreshToken.revogado.is_(False),
    )
    if exceto_id is not None:
        consulta = consulta.filter(RefreshToken.id != exceto_id)
    consulta.update({"revogado": True}, synchronize_session=False)


class UserService:

    @staticmethod
    def criar_usuario(db: Session, dados: UserCreate):

        usuario = UserRepository.buscar_por_email(db, dados.email)

        if usuario:
            raise Exception("E-mail já cadastrado.")

        # o primeiro usuario do sistema (dono da loja) ja nasce admin;
        # os demais (cadastrados depois, por um admin) nascem comuns
        eh_primeiro_usuario = len(UserRepository.listar(db)) == 0

        validar_senha_nova(dados.senha)
        senha_hash = gerar_hash(dados.senha)

        novo_usuario = User(
            nome=dados.nome,
            email=dados.email,
            senha=senha_hash,
            ativo=True,
            admin=eh_primeiro_usuario,
        )

        usuario = UserRepository.criar(db, novo_usuario)
        if eh_primeiro_usuario:
            LicencaService.comecar_teste(db)
        return usuario

    @staticmethod
    def listar_usuarios(db: Session):
        return UserRepository.listar(db)

    @staticmethod
    def existe_usuario(db: Session) -> bool:
        return len(UserRepository.listar(db)) > 0

    @staticmethod
    def atualizar(db: Session, user_id: int, dados, usuario_atual):

        usuario = UserRepository.buscar_por_id(db, user_id)

        if not usuario:
            raise Exception("Usuário não encontrado.")

        if usuario.id == usuario_atual.id and dados.ativo is False:
            raise Exception(
                "Você não pode desativar a própria conta."
            )

        campos = dados.model_dump(exclude_unset=True)

        if campos.get("perfil_id") is not None:
            if not db.query(Perfil).filter(
                Perfil.id == campos["perfil_id"]
            ).first():
                raise Exception("Perfil não encontrado.")

        if campos.get("loja_id") is not None:
            if not db.query(Loja).filter(Loja.id == campos["loja_id"]).first():
                raise Exception("Loja não encontrada.")

        # Se essa troca tira o admin (por remocao explicita da
        # administracao ou por desativar a conta) de quem hoje e' um
        # admin ativo, confere que sobra pelo menos mais um -- senao
        # ninguem mais consegue fazer nada que exige admin (aprovar
        # solicitacao, cadastrar usuario, cancelar venda, redefinir
        # senha de outro etc.), incluindo reverter essa mesma mudanca.
        perde_admin = usuario.admin and usuario.ativo and (
            campos.get("admin") is False or campos.get("ativo") is False
        )

        if perde_admin:
            outros_admins = (
                db.query(User)
                .filter(
                    User.admin.is_(True),
                    User.ativo.is_(True),
                    User.id != usuario.id,
                )
                .count()
            )

            if outros_admins == 0:
                raise Exception(
                    "Não é possível remover o único administrador "
                    "do sistema."
                )

        for campo, valor in campos.items():
            setattr(usuario, campo, valor)

        return UserRepository.atualizar(db, usuario)

    @staticmethod
    def excluir(db: Session, user_id: int, usuario_atual):
        """Exclui de vez a conta. Só passa se a pessoa nunca usou o
        sistema (sem venda, caixa, movimento...): com histórico o banco
        recusa e a saída é desativar o acesso."""

        usuario = UserRepository.buscar_por_id(db, user_id)

        if not usuario:
            raise Exception("Usuário não encontrado.")

        if usuario.id == usuario_atual.id:
            raise Exception("Você não pode excluir a própria conta.")

        if usuario.admin and usuario.ativo:
            outros_admins = (
                db.query(User)
                .filter(
                    User.admin.is_(True),
                    User.ativo.is_(True),
                    User.id != usuario.id,
                )
                .count()
            )
            if outros_admins == 0:
                raise Exception(
                    "Não é possível excluir o único administrador do sistema."
                )

        try:
            # sessões, aparelhos e avisos só pertencem à pessoa
            db.query(RefreshToken).filter(RefreshToken.usuario_id == usuario.id).delete()
            db.query(DeviceToken).filter(DeviceToken.usuario_id == usuario.id).delete()
            db.query(Notificacao).filter(Notificacao.usuario_id == usuario.id).delete()
            db.delete(usuario)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise Exception(
                f"{usuario.nome} tem histórico no sistema (vendas, caixa ou "
                "outros registros) e não pode ser excluído. Desative o acesso."
            )

    @staticmethod
    def trocar_senha(
        db: Session,
        usuario: User,
        senha_atual: str,
        senha_nova: str,
    ):
        """Usuário trocando a própria senha -- exige confirmar a senha
        atual antes, pra alguém que pegou uma sessão já aberta (token
        ainda válido) não conseguir travar o dono de fora só trocando
        a senha sem saber a antiga."""

        # `usuario` veio da sessao do get_current_user, outra sessao do
        # banco que a `db` da rota: gravar nele e dar commit em `db` nao
        # salvava nada (e o refresh falhava). Recarrega na sessao certa.
        sessao_atual_id = getattr(usuario, "sessao_atual_id", None)
        usuario = UserRepository.buscar_por_id(db, usuario.id)

        if not verificar_hash(senha_atual, usuario.senha):
            raise Exception("Senha atual incorreta.")

        if not senha_nova:
            raise Exception("Informe a nova senha.")

        validar_senha_nova(senha_nova)
        usuario.senha = gerar_hash(senha_nova)
        _revogar_sessoes(db, usuario.id, sessao_atual_id)

        return UserRepository.atualizar(db, usuario)

    @staticmethod
    def redefinir_senha(db: Session, user_id: int, senha_nova: str):
        """Admin redefinindo a senha de outro usuário (esqueceu a
        senha) -- não exige a senha atual, só o admin autenticado
        (ver get_current_admin na rota)."""

        usuario = UserRepository.buscar_por_id(db, user_id)

        if not usuario:
            raise Exception("Usuário não encontrado.")

        if not senha_nova:
            raise Exception("Informe a nova senha.")

        validar_senha_nova(senha_nova)
        usuario.senha = gerar_hash(senha_nova)
        _revogar_sessoes(db, usuario.id)

        return UserRepository.atualizar(db, usuario)
