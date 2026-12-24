from sqlalchemy.orm import Session

from app.models.movimento_caixa import MovimentoCaixa
from app.repositories.caixa_repository import CaixaRepository
from app.repositories.movimento_caixa_repository import (
    MovimentoCaixaRepository,
)
from app.schemas.movimento_caixa import MovimentoCaixaCreate
from app.services.notificacao_service import (
    NotificacaoService,
    moeda,
    nome_do_usuario,
)


class MovimentoCaixaService:

    # Unico ponto de entrada publico pra criar um movimento manual de
    # caixa (usado pela tela de sangria/suprimento). VENDA, PAGAMENTO
    # e RECEBIMENTO_FIADO sao criados por dentro de outros services
    # (venda_service, conta_pagar_service, movimento_fiado_service),
    # cada um com sua propria regra de negocio -- deixar esse endpoint
    # aceitar qualquer 'tipo' permitiria fabricar uma "venda" ou um
    # "recebimento de fiado" falso sem lastro nenhum, so inflando os
    # relatorios. Por isso so os dois tipos que a tela realmente usa
    # sao aceitos aqui.
    _TIPOS_PERMITIDOS = {"SANGRIA", "SUPRIMENTO"}

    @staticmethod
    def criar(
        db: Session,
        dados: MovimentoCaixaCreate,
        usuario_id: int,
        loja_id: int | None = None,
    ):

        tipo = dados.tipo.upper()

        if tipo not in MovimentoCaixaService._TIPOS_PERMITIDOS:
            raise Exception(
                'Tipo de movimento inválido. Use "sangria" ou '
                '"suprimento".'
            )

        if dados.valor <= 0:
            raise Exception("Informe um valor maior que zero.")

        caixa = CaixaRepository.buscar_aberto(
            db, usuario_id, loja_id, para_atualizar=True
        )

        if not caixa:
            raise Exception("Não existe caixa aberto.")

        movimento = MovimentoCaixa(
            caixa_id=caixa.id,
            usuario_id=usuario_id,
            tipo=tipo,
            descricao=dados.descricao,
            valor=dados.valor,
        )

        if tipo == "SUPRIMENTO":
            caixa.saldo_final += movimento.valor
        else:
            caixa.saldo_final -= movimento.valor

        # um commit so' pro saldo E o movimento: antes eram dois, e se
        # o segundo falhasse o saldo do caixa mudava sem lancamento
        # nenhum -- fechamento nao batia e ninguem sabia por que
        db.add(caixa)

        movimento = MovimentoCaixaRepository.criar(
            db,
            movimento
        )

        sangria = tipo == "SANGRIA"
        NotificacaoService.enviar_para_admins(
            db,
            "Sangria no caixa" if sangria else "Suprimento no caixa",
            f"{nome_do_usuario(db, usuario_id)} "
            f"{'tirou' if sangria else 'colocou'} {moeda(movimento.valor)} "
            f"{'do' if sangria else 'no'} caixa"
            + (f": {movimento.descricao}" if movimento.descricao else "."),
        )

        return movimento

    @staticmethod
    def listar(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        loja_id: int | None = None,
        data_inicio=None,
        dono_id: int | None = None,
    ):
        return MovimentoCaixaRepository.listar(
            db, skip, limit, loja_id, data_inicio, dono_id
        )

    @staticmethod
    def listar_por_caixa(
        db: Session,
        caixa_id: int,
        loja_id: int | None = None,
        dono_id: int | None = None,
    ):
        return MovimentoCaixaRepository.listar_por_caixa(
            db, caixa_id, loja_id, dono_id
        )

    @staticmethod
    def listar_por_tipo(
        db: Session,
        tipo: str,
        loja_id: int | None = None,
        dono_id: int | None = None,
    ):
        return MovimentoCaixaRepository.listar_por_tipo(db, tipo, loja_id, dono_id)