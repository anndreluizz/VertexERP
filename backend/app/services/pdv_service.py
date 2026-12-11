import difflib

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from app.models.item_venda import ItemVenda
from app.models.produto import Produto
from app.models.venda import Venda
from app.repositories.estoque_loja_repository import EstoqueLojaRepository


_COM_ACENTO = "áàâãäéèêëíìîïóòôõöúùûüç"
_SEM_ACENTO = "aaaaaeeeeiiiiooooouuuuc"


def _sem_acento(coluna):
    # translate() em vez da extensao unaccent: o Postgres portatil da loja nao a traz
    # lower() do Postgres da loja nao minuscula "Ç"/"Ã" (locale C): troca as
    # maiusculas acentuadas antes
    return func.lower(
        func.translate(
            coluna, _COM_ACENTO + _COM_ACENTO.upper(), _SEM_ACENTO + _SEM_ACENTO
        )
    )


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
        # a palavra digitada precisa COMECAR uma palavra do nome ("ana" acha
        # "ana maria", nao "banana"); em qualquer ordem. Codigo: so' pedaco.
        filtros = [
            or_(
                nome.like(f"{p}%"),
                nome.like(f"% {p}%"),
                func.lower(Produto.codigo).like(f"%{p}%"),
                Produto.codigo_barras.like(f"%{p}%"),
            )
            for p in palavras
        ]

        produtos = PDVService._consultar(db, filtros, nome, palavras[0], limite)

        if not produtos:
            # sem resultado: tenta corrigir erro de digitacao ("camizeta")
            produtos = PDVService._tolerar_erro(db, palavras, nome, limite)

        mapa = {}
        if loja_id is not None:
            mapa = EstoqueLojaRepository.quantidades_por_loja(
                db, [p.id for p in produtos], loja_id
            )

        return [
            _para_dict(p, mapa.get(p.id, 0) if loja_id is not None else p.estoque)
            for p in produtos
        ]

    @staticmethod
    def _consultar(db, filtros, nome, primeira, limite):
        vendido = (
            db.query(func.coalesce(func.sum(ItemVenda.quantidade), 0))
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .filter(ItemVenda.produto_id == Produto.id, Venda.status != "CANCELADA")
            .correlate(Produto)
            .scalar_subquery()
        )
        return (
            db.query(Produto)
            .filter(Produto.ativo.is_(True), and_(*filtros))
            .order_by(
                # com estoque primeiro, depois o que comeca com o digitado,
                # depois o que mais vende, depois alfabetico
                case((Produto.estoque > 0, 0), else_=1),
                case((nome.like(f"{primeira}%"), 0), else_=1),
                vendido.desc(),
                Produto.nome,
            )
            .limit(limite)
            .all()
        )

    @staticmethod
    def _tolerar_erro(db, palavras, nome, limite):
        # sem pg_trgm no Postgres portatil: compara no Python so' os nomes
        # ativos (centenas de linhas) e troca cada palavra pela mais parecida
        nomes = db.query(Produto.nome).filter(Produto.ativo.is_(True)).all()
        vocabulario = {
            w for (n,) in nomes for w in _normalizar(n or "").split() if len(w) >= 3
        }
        corrigidas = []
        for p in palavras:
            if len(p) < 4:
                return []
            achou = difflib.get_close_matches(p, vocabulario, n=1, cutoff=0.8)
            if not achou:
                return []
            corrigidas.append(achou[0])
        filtros = [
            or_(nome.like(f"{c}%"), nome.like(f"% {c}%")) for c in corrigidas
        ]
        return PDVService._consultar(db, filtros, nome, corrigidas[0], limite)
