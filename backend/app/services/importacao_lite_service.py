"""Traz os dados de uma loja que usava o Vertex Lite (app de celular) e
passou pro ERP. O backup do Lite e' o proprio banco SQLite dele.

Entram: produtos, clientes, saldo do fiado e contas a pagar em aberto.
As vendas antigas ficam no Lite: aqui virariam faturamento e caixa que
este sistema nunca viu.

O que ja' existe no ERP nunca e' alterado, entao importar o mesmo arquivo
de novo so' acrescenta o que faltar. Tudo entra num commit so'."""
import base64
import binascii
import os
import re
import sqlite3
import tempfile
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.cliente_observacao import ClienteObservacao
from app.models.conta_pagar import ContaPagar
from app.models.estoque_loja import EstoqueLoja
from app.models.movimento_fiado import MovimentoFiado
from app.models.produto import Produto
from app.repositories.produto_repository import ProdutoRepository
from app.schemas.importacao_lite import ResumoImportacaoLite

ORIGEM = "Trazido do Vertex Lite"
_TAMANHO_MAXIMO = 60 * 1024 * 1024
_NAO_E_BACKUP = "Esse arquivo não é um backup do Vertex Lite."
_TABELAS = {
    "clientes", "produtos", "vendas", "venda_itens", "venda_pagamentos",
    "pagamentos", "contas", "config",
}
_TRAVA = 7_201_902  # so' uma importacao por vez (clique duplo, dois terminais)

_SQL_CLIENTES = """
    SELECT * FROM (
        SELECT c.*,
            COALESCE((SELECT SUM(vp.valor) FROM venda_pagamentos vp
                JOIN vendas v ON v.id = vp.venda_id
                WHERE v.cliente_id = c.id AND vp.forma = 'fiado'
                AND v.cancelada = 0), 0)
            - COALESCE((SELECT SUM(p.valor) FROM pagamentos p
                WHERE p.cliente_id = c.id), 0) AS saldo,
            (SELECT MAX(v.data) FROM venda_pagamentos vp
                JOIN vendas v ON v.id = vp.venda_id
                WHERE v.cliente_id = c.id AND vp.forma = 'fiado'
                AND v.cancelada = 0) AS ultima_compra
        FROM clientes c)
    WHERE ativo = 1 OR saldo <> 0 ORDER BY id"""

_SQL_PRODUTOS = """
    SELECT p.*, EXISTS(SELECT 1 FROM venda_itens i WHERE i.produto_id = p.id
        AND i.qtd <> ROUND(i.qtd)) AS vendeu_fracionado
    FROM produtos p WHERE p.ativo = 1 ORDER BY p.id"""


def _reais(centavos) -> Decimal:
    return Decimal(int(centavos or 0)) / 100


def _moeda(valor: Decimal) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _digitos(texto) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def _chave(texto) -> str:
    return " ".join(str(texto or "").split()).casefold()


def _texto(valor, limite: int) -> str:
    return " ".join(str(valor or "").split())[:limite]


def _data(texto) -> datetime:
    data = datetime.fromisoformat(str(texto))
    return data.replace(tzinfo=None)


def _ler(arquivo_base64: str) -> dict:
    try:
        conteudo = base64.b64decode(arquivo_base64, validate=True)
    except (binascii.Error, ValueError):
        raise Exception(_NAO_E_BACKUP)

    if len(conteudo) > _TAMANHO_MAXIMO:
        raise Exception("Esse arquivo é grande demais para ser um backup do Vertex Lite.")
    if not conteudo.startswith(b"SQLite format 3\x00"):
        raise Exception(_NAO_E_BACKUP)

    with tempfile.TemporaryDirectory() as pasta:
        caminho = os.path.join(pasta, "lite.db")
        with open(caminho, "wb") as f:
            f.write(conteudo)
        try:
            # immutable: nao cria -wal/-shm nem escreve no arquivo
            with closing(sqlite3.connect(
                f"file:{caminho.replace(os.sep, '/')}?mode=ro&immutable=1", uri=True,
            )) as lite:
                lite.row_factory = sqlite3.Row
                lite.execute("PRAGMA trusted_schema = OFF")
                itens = lite.execute("SELECT type, name FROM sqlite_master").fetchall()
                # o app nunca cria gatilho nem visao: se houver, foi mexido
                if any(i["type"] in ("trigger", "view") for i in itens):
                    raise Exception(_NAO_E_BACKUP)
                tabelas = {i["name"] for i in itens if i["type"] == "table"}
                if not _TABELAS <= tabelas:
                    if _TABELAS - {"venda_pagamentos"} <= tabelas:
                        raise Exception(
                            "Esse backup é de uma versão antiga do Vertex Lite. "
                            "Atualize o app no celular e mande o arquivo de novo."
                        )
                    raise Exception(_NAO_E_BACKUP)
                if lite.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise Exception("Esse backup está danificado. Mande o arquivo de novo pelo app.")

                def todos(sql):
                    return [dict(linha) for linha in lite.execute(sql)]

                loja = todos("SELECT valor FROM config WHERE chave = 'loja_nome'")
                return {
                    "loja": loja[0]["valor"] if loja else None,
                    "produtos": todos(_SQL_PRODUTOS),
                    "clientes": todos(_SQL_CLIENTES),
                    "contas": todos("SELECT * FROM contas WHERE pago_em IS NULL ORDER BY id"),
                }
        except sqlite3.Error:
            raise Exception(_NAO_E_BACKUP)


def _planejar_produtos(db: Session, linhas: list[dict], avisos: list[str]):
    novos, existentes = [], 0
    por_barras, por_codigo, por_nome = {}, {}, defaultdict(list)
    for id_, codigo, barras, nome in db.query(
        Produto.id, Produto.codigo, Produto.codigo_barras, Produto.nome
    ):
        por_codigo[codigo] = nome
        if barras:
            por_barras[barras] = nome
        else:
            por_nome[_chave(nome)].append(id_)

    proximo = ProdutoRepository.proximo_codigo_interno(db)
    # codigos curtos do proprio arquivo ficam reservados pros seus donos
    reservados = {
        _digitos(p["codigo"]).zfill(4) for p in linhas
        if str(p["codigo"]).strip().isdigit() and len(str(p["codigo"]).strip()) <= 6
    }
    usados = set()

    for p in linhas:
        nome = _texto(p["nome"], 150)
        original = str(p["codigo"] or "").strip()
        # mesma regra do cadastro manual (ver ProdutoService.criar)
        curto = original.isdigit() and len(original) <= 6
        codigo = original.zfill(4) if curto else None
        barras = original[:50] if original and not curto else None

        if barras and barras in por_barras:
            existentes += 1
            continue
        if por_nome[_chave(nome)]:
            por_nome[_chave(nome)].pop()  # cada um do ERP casa uma vez so'
            existentes += 1
            continue
        if (barras and barras in usados) or (codigo and codigo in usados):
            avisos.append(f"{nome}: o código {original} está repetido no Lite. Entrou sem ele.")
            codigo = barras = None
        if codigo and codigo in por_codigo:
            avisos.append(
                f"{nome}: o código {codigo} já é de outro produto aqui "
                f"({por_codigo[codigo]}). Entrou com um código novo."
            )
            codigo = None
        if codigo is None:
            while str(proximo).zfill(4) in por_codigo or str(proximo).zfill(4) in reservados:
                proximo += 1
            codigo = str(proximo).zfill(4)
            proximo += 1
        usados.update(c for c in (codigo, barras) if c)

        estoque = Decimal(str(p["estoque"] or 0)).quantize(Decimal("0.001"))
        if estoque < 0:
            avisos.append(f"{nome}: estava com estoque negativo no Lite. Entrou com 0.")
            estoque = Decimal("0")
        fracionado = bool(p["vendeu_fracionado"]) or estoque != estoque.to_integral_value()
        if fracionado:
            avisos.append(f"{nome}: é vendido em quantidade quebrada. Entrou como KG, confira a unidade.")

        novos.append(Produto(
            codigo=codigo, codigo_barras=barras, nome=nome,
            preco_venda=_reais(p["preco"]), preco_custo=_reais(p["custo"]),
            estoque=estoque,
            estoque_minimo=max(
                Decimal("0"),
                Decimal(str(p["estoque_minimo"] or 0)).quantize(Decimal("0.001")),
            ),
            unidade="KG" if fracionado else "UN", ativo=True,
        ))
    return novos, existentes


def _planejar_clientes(db: Session, linhas: list[dict], avisos: list[str]):
    """Devolve [(cliente, linha do Lite)] dos novos, quantos ja' existiam e
    [(cliente, valor, linha)] do fiado a lancar."""
    novos, existentes, fiados = [], 0, []
    por_cpf, por_contato = {}, defaultdict(list)
    for c in db.query(Cliente).order_by(Cliente.id.desc()):
        if _digitos(c.cpf_cnpj):
            por_cpf[_digitos(c.cpf_cnpj)] = c
        if c.ativo:
            por_contato[(_chave(c.nome), _digitos(c.telefone))].append(c)
    ja_lancado = {
        id_ for (id_,) in db.query(MovimentoFiado.cliente_id)
        .filter(MovimentoFiado.descricao.like(f"{ORIGEM}%"))
    }
    casados = set()

    for linha in linhas:
        nome = _texto(linha["nome"], 150)
        cpf = _digitos(linha["cpf"])
        contato = por_contato[(_chave(nome), _digitos(linha["telefone"]))]
        while contato and contato[-1].id in casados:
            contato.pop()

        cliente = por_cpf.get(cpf) if cpf else None
        if cliente is not None and (cliente.id is None or cliente.id in casados):
            avisos.append(f"{nome}: o CPF está repetido no Lite. Entrou sem CPF.")
            cliente, cpf = None, ""
        # mesmo nome e telefone, mas cada um com um CPF: sao pessoas diferentes
        if cliente is None and contato and not (
            cpf and _digitos(contato[-1].cpf_cnpj) not in ("", cpf)
        ):
            cliente = contato.pop()

        if cliente is not None:
            casados.add(cliente.id)
            existentes += 1
        else:
            cliente = Cliente(
                nome=nome,
                cpf_cnpj=_texto(linha["cpf"], 20) if cpf else None,
                telefone=_texto(linha["telefone"], 20) or None,
                endereco=_texto(linha["endereco"], 255) or None,
                limite_credito=_reais(linha["limite"]) if linha["limite"] else None,
                ativo=True,
            )
            if cpf:
                por_cpf[cpf] = cliente
            novos.append((cliente, linha))

        saldo = _reais(linha["saldo"])
        if saldo < 0:
            avisos.append(f"{nome}: tem {_moeda(-saldo)} de crédito no Lite. Lance o haver na ficha do cliente.")
        elif saldo > 0 and cliente.id not in ja_lancado:
            fiados.append((cliente, saldo, linha))
    return novos, existentes, fiados


def _planejar_contas(db: Session, linhas: list[dict], loja_id: int | None):
    ja_vieram = defaultdict(int)
    for c in db.query(ContaPagar).filter(ContaPagar.observacao == ORIGEM):
        ja_vieram[(c.descricao, c.data_vencimento.date(), c.valor)] += 1

    novas = []
    for linha in linhas:
        descricao, valor = _texto(linha["descricao"], 120), _reais(linha["valor"])
        vencimento = _data(linha["vencimento"])
        chave = (descricao, vencimento.date(), valor)
        if ja_vieram[chave]:
            ja_vieram[chave] -= 1
            continue
        novas.append(ContaPagar(
            descricao=descricao, valor=valor, data_vencimento=vencimento,
            observacao=ORIGEM, status="PENDENTE", loja_id=loja_id,
        ))
    return novas


class ImportacaoLiteService:

    @staticmethod
    def importar(
        db: Session,
        arquivo_base64: str,
        usuario_id: int,
        loja_id: int | None = None,
        gravar: bool = False,
    ) -> ResumoImportacaoLite:
        """gravar=False e' a conferencia: mesmo calculo, sem tocar no banco."""

        lite = _ler(arquivo_base64)

        if gravar:
            db.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": _TRAVA})

        avisos: list[str] = []
        produtos, produtos_existentes = _planejar_produtos(db, lite["produtos"], avisos)
        clientes, clientes_existentes, fiados = _planejar_clientes(db, lite["clientes"], avisos)
        contas = _planejar_contas(db, lite["contas"], loja_id)

        resumo = ResumoImportacaoLite(
            loja=lite["loja"] or None,
            produtos_novos=len(produtos),
            produtos_existentes=produtos_existentes,
            clientes_novos=len(clientes),
            clientes_existentes=clientes_existentes,
            fiado_clientes=len(fiados),
            fiado_total=sum((valor for _, valor, _ in fiados), Decimal("0")),
            contas_novas=len(contas),
            contas_total=sum((c.valor for c in contas), Decimal("0")),
            avisos=avisos,
        )

        if not gravar:
            return resumo

        try:
            for cliente, _ in clientes:
                cliente.loja_id = loja_id
            db.add_all([*produtos, *(c for c, _ in clientes), *contas])
            db.flush()

            if loja_id is not None:
                # sem a linha da loja o estoque sumiria no primeiro ajuste
                # (ver ProdutoService.criar)
                db.add_all(EstoqueLoja(
                    produto_id=p.id, loja_id=loja_id,
                    quantidade=p.estoque, estoque_minimo=p.estoque_minimo,
                ) for p in produtos)

            for cliente, linha in clientes:
                notas = [str(linha["observacao"] or "").strip()]
                if linha["apelido"]:
                    notas.insert(0, f"Apelido: {linha['apelido']}")
                nota = "\n".join(n for n in notas if n)[:1000]
                if nota:
                    db.add(ClienteObservacao(
                        cliente_id=cliente.id, usuario_id=usuario_id, texto=nota,
                    ))

            for cliente, valor, linha in fiados:
                cliente.ativo = True  # quem deve precisa aparecer na lista
                ultima = f" (última compra em {_data(linha['ultima_compra']):%d/%m/%Y})" \
                    if linha["ultima_compra"] else ""
                # a data e' a de hoje de proposito: com a antiga, o lembrete
                # automatico do WhatsApp cobraria todo mundo de uma vez
                db.add(MovimentoFiado(
                    cliente_id=cliente.id, usuario_id=usuario_id, tipo="COMPRA",
                    valor=valor, descricao=f"{ORIGEM}: saldo do fiado{ultima}",
                ))
            db.commit()
        except Exception:
            db.rollback()
            raise

        return resumo
