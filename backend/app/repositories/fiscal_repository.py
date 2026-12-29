from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.models.loja_fiscal import LojaFiscal
from app.models.produto import Produto

# CSOSN com substituicao tributaria: so' nesses o CEST e' obrigatorio
CSOSN_COM_ST = ("201", "202", "203", "500")

_PENDENTE = or_(
    Produto.ncm.is_(None),
    Produto.cfop.is_(None),
    Produto.csosn.is_(None),
    Produto.origem.is_(None),
    and_(Produto.csosn.in_(CSOSN_COM_ST), Produto.cest.is_(None)),
)


class FiscalRepository:

    @staticmethod
    def buscar_loja(db: Session, loja_id: int):
        return db.get(LojaFiscal, loja_id)

    @staticmethod
    def contar(db: Session) -> tuple[int, int]:
        """(produtos ativos, ativos com dado fiscal faltando)"""
        ativos = db.query(func.count(Produto.id)).filter(Produto.ativo.is_(True))
        return ativos.scalar(), ativos.filter(_PENDENTE).scalar()

    @staticmethod
    def listar_produtos(
        db: Session, pendentes: bool, busca: str | None,
        categoria: str | None, skip: int, limit: int,
    ):
        query = db.query(Produto).filter(Produto.ativo.is_(True))

        if pendentes:
            query = query.filter(_PENDENTE)
        if categoria:
            query = query.filter(Produto.categoria == categoria)
        if busca:
            query = query.filter(or_(
                Produto.nome.icontains(busca, autoescape=True),
                Produto.codigo.icontains(busca, autoescape=True),
                Produto.codigo_barras.icontains(busca, autoescape=True),
                Produto.ncm.startswith(busca, autoescape=True),
            ))

        return query.count(), (
            query.order_by(Produto.nome, Produto.id).offset(skip).limit(limit).all()
        )

    @staticmethod
    def produtos_para_preencher(
        db: Session, produto_ids: list[int] | None, categoria: str | None
    ):
        query = db.query(Produto).filter(Produto.ativo.is_(True))
        if produto_ids is not None:
            query = query.filter(Produto.id.in_(produto_ids))
        if categoria is not None:
            query = query.filter(Produto.categoria == categoria)
        return query.all()
