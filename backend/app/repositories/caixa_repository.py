from sqlalchemy.orm import Session

from app.models.caixa import Caixa
from app.models.movimento_caixa import MovimentoCaixa
from app.models.user import User


class CaixaRepository:

    @staticmethod
    def criar(db: Session, caixa: Caixa):
        db.add(caixa)
        db.commit()
        db.refresh(caixa)
        return caixa

    @staticmethod
    def buscar_aberto(
        db: Session,
        usuario_id: int,
        loja_id: int | None = None,
        para_atualizar: bool = False,
        aceitar_vencido: bool = False,
    ):
        # loja_id filtra o caixa aberto pela loja alem do usuario -- sem
        # isso, um admin com caixa aberto na Matriz nao conseguiria abrir
        # (nem operar) um caixa separado na Filial, porque o sistema
        # acharia que ele "ja tem caixa aberto" (o da outra loja)
        query = (
            db.query(Caixa)
            .filter(Caixa.status == "ABERTO")
            .filter(Caixa.usuario_id == usuario_id)
        )

        if loja_id is not None:
            query = query.filter(Caixa.loja_id == loja_id)

        # para_atualizar=True em quem vai mexer em saldo_final: trava a
        # linha ate o commit, senao duas operacoes simultaneas no mesmo
        # caixa (venda + sangria, dois terminais com o mesmo login)
        # perdiam uma das somas
        if para_atualizar:
            query = query.with_for_update()

        caixa = query.first()

        # caixa aberto ha mais de 24h nao opera (venda, sangria,
        # recebimento...): tem que fechar e abrir outro. So trava quem
        # vai mexer no saldo; fechar e ajuste de fiado passam aceitar_vencido
        if caixa and para_atualizar and not aceitar_vencido and caixa.vencido:
            raise Exception(
                "Este caixa está aberto há mais de 24 horas. Feche o caixa "
                "e abra um novo para continuar."
            )

        return caixa

    @staticmethod
    def buscar_para_estorno(
        db: Session,
        usuario_id: int,
        venda_id: int,
        loja_id: int | None = None,
    ):
        """Caixa (travado) que recebe o estorno de uma venda. Quem cancela
        ou devolve nem sempre e' quem abriu o caixa -- ex: a vendedora
        abre, o dono cancela. Ordem: o caixa de quem esta estornando; o
        caixa em que a venda entrou, se ainda aberto; o unico caixa
        aberto da loja. Com varios abertos nao da pra adivinhar de qual
        gaveta sai o dinheiro. Levanta Exception se nao achar."""

        caixa = CaixaRepository.buscar_aberto(
            db, usuario_id, loja_id, para_atualizar=True
        )
        if caixa:
            return caixa

        query = db.query(Caixa).filter(Caixa.status == "ABERTO")
        if loja_id is not None:
            query = query.filter(Caixa.loja_id == loja_id)
        abertos = query.order_by(Caixa.id).with_for_update().all()

        if not abertos:
            raise Exception(
                "Não existe caixa aberto na loja dessa venda. Abra o caixa "
                "dessa loja antes de cancelar ou devolver, para que o "
                "estorno seja registrado corretamente."
            )

        validos = [c for c in abertos if not c.vencido]
        if not validos:
            raise Exception(
                "O caixa dessa loja está aberto há mais de 24 horas. Feche "
                "o caixa e abra um novo para continuar."
            )

        # o movimento da venda so' guarda o numero dela na descricao
        da_venda = {
            caixa_id for (caixa_id,) in db.query(MovimentoCaixa.caixa_id).filter(
                MovimentoCaixa.caixa_id.in_([c.id for c in validos]),
                MovimentoCaixa.tipo == "VENDA",
                MovimentoCaixa.descricao == f"Venda #{venda_id}",
            )
        }
        for caixa in validos:
            if caixa.id in da_venda:
                return caixa

        if len(validos) == 1:
            return validos[0]

        nomes = ", ".join(
            nome for (nome,) in db.query(User.nome)
            .filter(User.id.in_([c.usuario_id for c in validos]))
            .order_by(User.nome)
        )
        raise Exception(
            f"Há mais de um caixa aberto nessa loja ({nomes}) e nenhum é "
            "seu. Abra o seu caixa ou peça para um deles fazer o estorno."
        )

    @staticmethod
    def atualizar(db: Session, caixa: Caixa):
        db.commit()
        db.refresh(caixa)
        return caixa

    @staticmethod
    def listar(db: Session, limite: int = 20, loja_id: int | None = None):
        query = db.query(Caixa)

        if loja_id is not None:
            query = query.filter(Caixa.loja_id == loja_id)

        return (
            query
            .order_by(Caixa.data_abertura.desc())
            .limit(limite)
            .all()
        )