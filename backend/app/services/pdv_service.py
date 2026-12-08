from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from app.models.produto import Produto
from app.repositories.estoque_loja_repository import EstoqueLojaRepository


_COM_ACENTO = "áàâãäéèêëíìîïóòôõöúùûüç"
_SEM_ACENTO = "aaaaaeeeeiiiiooooouuuuc"


def _sem_acento(coluna):
    # translate() em vez da extensao unaccent: o Postgres portatil da loja nao a traz
    return func.translate(func.lower(coluna), _COM_ACENTO, _SEM_ACENTO)


def _normalizar(texto):
    return texto.lower().translate(str.maketrans(_COM_ACENTO, _SEM_ACENTO))


def _para_dict(produto: Produto, estoque):
    return {
        "id": produto.id,
        "codigo": produto.codigo,
        "codigo_barras": produto.codigo_barras,
        "nome": produto.nome,
        "preco": produto.preco_efetivo,
        "estoque": estoque,
        "tem_foto": produto.tem_foto,
        "favorito": produto.favorito,
        "unidade": produto.unidade or "UN",
    }


class PDVService:

    @staticmethod
    def buscar_produto(
        db: Session,
        codigo: str,
        loja_id: int | None = None,
    ):

        produto = (
            db.query(Produto)
            .filter(
                (Produto.codigo == codigo)
                | (Produto.codigo_barras == codigo)
                # "1" digitado no caixa acha o codigo interno "0001"
                | (Produto.codigo == codigo.zfill(4))
            )
            .first()
        )

        if produto is None:
            raise Exception(
                "Produto não encontrado."
            )

        estoque = produto.estoque
        if loja_id is not None:
            estoque = EstoqueLojaRepository.quantidades_por_loja(
                db, [produto.id], loja_id
            ).get(produto.id, 0)

        return _para_dict(produto, estoque)

    @staticmethod
    def pesquisar(
        db: Session,
        termo: str,
        loja_id: int | None = None,
        limite: int = 20,
    ):

        palavras = _normalizar(termo).split()
        if not palavras:
            return []

        nome = _sem_acento(Produto.nome)
        # cada palavra precisa aparecer em algum campo, em qualquer ordem
        filtros = [
            or_(
                nome.like(f"%{p}%"),
                func.lower(Produto.codigo).like(f"%{p}%"),
                Produto.codigo_barras.like(f"%{p}%"),
            )
            for p in palavras
        ]

        produtos = (
            db.query(Produto)
            .filter(Produto.ativo.is_(True), and_(*filtros))
            .order_by(
                # o que comeca com o digitado vem antes do que so' contem
                case((nome.like(f"{palavras[0]}%"), 0), else_=1),
                Produto.nome,
            )
            .limit(limite)
            .all()
        )

        mapa = {}
        if loja_id is not None:
            mapa = EstoqueLojaRepository.quantidades_por_loja(
                db, [p.id for p in produtos], loja_id
            )

        return [
            _para_dict(p, mapa.get(p.id, 0) if loja_id is not None else p.estoque)
            for p in produtos
        ]