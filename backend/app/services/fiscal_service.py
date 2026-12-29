import re

from sqlalchemy.orm import Session

from app.models.loja_fiscal import LojaFiscal
from app.models.produto import Produto
from app.repositories.fiscal_repository import CSOSN_COM_ST, FiscalRepository
from app.repositories.loja_repository import LojaRepository
from app.schemas.fiscal import (
    LojaFiscalResponse,
    LojaFiscalUpdate,
    ProdutoFiscalResponse,
    ProdutosFiscaisUpdate,
)

CSOSN_VALIDOS = {
    "101", "102", "103", "201", "202", "203", "300", "400", "500", "900",
}

UFS = set(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS "
    "SC SE SP TO".split()
)

_OBRIGATORIOS_LOJA = {
    "razao_social": "razão social",
    "cnpj": "CNPJ",
    "inscricao_estadual": "inscrição estadual",
    "regime": "regime tributário",
    "cep": "CEP",
    "logradouro": "rua",
    "numero": "número",
    "bairro": "bairro",
    "municipio": "cidade",
    "uf": "estado",
}

_CAMPOS_PRODUTO = ("ncm", "cest", "cfop", "csosn", "origem")


def _digitos(valor: str) -> str:
    return re.sub(r"[\s./-]", "", valor)


def cnpj_valido(cnpj: str) -> bool:
    """Confere os digitos verificadores. Aceita o CNPJ com letras (o
    valor de cada caractere e' o codigo ASCII menos 48, regra da Receita,
    que da' o proprio numero quando e' digito)."""

    if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", cnpj) or len(set(cnpj)) == 1:
        return False

    valores = [ord(c) - 48 for c in cnpj]

    for tamanho in (12, 13):
        pesos = [(tamanho - 1 - i) % 8 + 2 for i in range(tamanho)]
        resto = sum(v * p for v, p in zip(valores, pesos)) % 11
        if valores[tamanho] != (0 if resto < 2 else 11 - resto):
            return False

    return True


def _ncm(valor: str) -> str:
    valor = _digitos(valor)
    if not re.fullmatch(r"[0-9]{8}", valor) or valor == "00000000":
        raise Exception("O NCM precisa ter 8 números.")
    return valor


def _cest(valor: str) -> str:
    valor = _digitos(valor)
    if not re.fullmatch(r"[0-9]{7}", valor) or valor == "0000000":
        raise Exception("O CEST precisa ter 7 números.")
    return valor


def _cfop(valor: str) -> str:
    valor = _digitos(valor)
    # venda no balcao e' sempre operacao dentro do estado (5xxx)
    if not re.fullmatch(r"5[0-9]{3}", valor):
        raise Exception("O CFOP de venda no balcão tem 4 números e começa com 5.")
    return valor


def _csosn(valor: str) -> str:
    valor = _digitos(valor)
    if valor not in CSOSN_VALIDOS:
        raise Exception(
            "CSOSN inválido. Use um destes: " + ", ".join(sorted(CSOSN_VALIDOS)) + "."
        )
    return valor


def _origem(valor: str) -> str:
    valor = _digitos(valor)
    if not re.fullmatch(r"[0-8]", valor):
        raise Exception("A origem do produto vai de 0 a 8.")
    return valor


_VALIDADORES = {
    "ncm": _ncm, "cest": _cest, "cfop": _cfop, "csosn": _csosn, "origem": _origem,
}


def faltando_no_produto(produto: Produto) -> list[str]:
    """Mesma regra do filtro _PENDENTE do FiscalRepository."""

    faltando = [
        rotulo for campo, rotulo in (
            ("ncm", "NCM"), ("cfop", "CFOP"), ("csosn", "CSOSN"),
            ("origem", "origem"),
        ) if not getattr(produto, campo)
    ]
    if produto.csosn in CSOSN_COM_ST and not produto.cest:
        faltando.append("CEST")
    return faltando


class FiscalService:

    @staticmethod
    def buscar_loja(db: Session, loja_id: int) -> LojaFiscalResponse:
        if LojaRepository.buscar_por_id(db, loja_id) is None:
            raise Exception("Loja não encontrada.")

        fiscal = FiscalRepository.buscar_loja(db, loja_id) or LojaFiscal(
            loja_id=loja_id
        )
        resposta = LojaFiscalResponse.model_validate(fiscal)
        resposta.faltando = [
            rotulo for campo, rotulo in _OBRIGATORIOS_LOJA.items()
            if not getattr(fiscal, campo)
        ]
        return resposta

    @staticmethod
    def atualizar_loja(
        db: Session, loja_id: int, dados: LojaFiscalUpdate
    ) -> LojaFiscalResponse:
        """Aceita cadastro incompleto (da' pra salvar e terminar depois),
        mas nao aceita dado errado."""

        if LojaRepository.buscar_por_id(db, loja_id) is None:
            raise Exception("Loja não encontrada.")

        campos = dados.model_dump(exclude_unset=True, mode="json")
        campos = {c: (v or "").strip() or None for c, v in campos.items()}

        for campo in ("cnpj", "cep", "inscricao_estadual"):
            if campos.get(campo):
                campos[campo] = _digitos(campos[campo]).upper()

        if campos.get("cnpj") and not cnpj_valido(campos["cnpj"]):
            raise Exception("CNPJ inválido. Confira os números.")
        if campos.get("cep") and not re.fullmatch(r"[0-9]{8}", campos["cep"]):
            raise Exception("O CEP precisa ter 8 números.")
        if campos.get("inscricao_estadual") and not re.fullmatch(
            r"[0-9]{2,14}", campos["inscricao_estadual"]
        ):
            raise Exception("A inscrição estadual tem só números.")
        if campos.get("uf"):
            campos["uf"] = campos["uf"].upper()
            if campos["uf"] not in UFS:
                raise Exception("Estado inválido. Use a sigla, por exemplo AM.")

        for campo, valor in campos.items():
            limite = getattr(LojaFiscal, campo).type.length
            if valor and len(valor) > limite:
                raise Exception(f"Texto grande demais (máximo {limite} letras).")

        fiscal = FiscalRepository.buscar_loja(db, loja_id)
        if fiscal is None:
            fiscal = LojaFiscal(loja_id=loja_id)
            db.add(fiscal)

        for campo, valor in campos.items():
            setattr(fiscal, campo, valor)

        db.commit()
        return FiscalService.buscar_loja(db, loja_id)

    @staticmethod
    def listar_produtos(
        db: Session, pendentes: bool = False, busca: str | None = None,
        categoria: str | None = None, skip: int = 0, limit: int = 100,
    ):
        total, quantos_pendentes = FiscalRepository.contar(db)
        encontrados, produtos = FiscalRepository.listar_produtos(
            db, pendentes, (busca or "").strip() or None, categoria, skip, limit
        )

        itens = []
        for produto in produtos:
            item = ProdutoFiscalResponse.model_validate(produto)
            item.faltando = faltando_no_produto(produto)
            itens.append(item)

        return {
            "total": total, "pendentes": quantos_pendentes,
            "encontrados": encontrados, "itens": itens,
        }

    @staticmethod
    def preencher_produtos(db: Session, dados: ProdutosFiscaisUpdate) -> int:
        """Devolve quantos produtos mudaram de verdade."""

        # exatamente um dos dois: sem isso, um pedido vazio pegaria o
        # catalogo inteiro
        if bool(dados.produto_ids) == bool(dados.categoria):
            raise Exception("Escolha os produtos ou uma categoria.")

        novos = {
            campo: _VALIDADORES[campo](valor) if (valor or "").strip() else None
            for campo, valor in dados.model_dump(
                exclude_unset=True, include=set(_CAMPOS_PRODUTO)
            ).items()
        }
        if not novos:
            raise Exception("Preencha pelo menos um campo fiscal.")

        alterados = 0
        for produto in FiscalRepository.produtos_para_preencher(
            db, dados.produto_ids or None, dados.categoria or None
        ):
            mudou = False
            for campo, valor in novos.items():
                atual = getattr(produto, campo)
                if atual == valor or (dados.so_vazios and atual):
                    continue
                setattr(produto, campo, valor)
                mudou = True
            alterados += mudou

        db.commit()
        return alterados

    @staticmethod
    def completar_pelo_xml(
        db: Session, produto: Produto, ncm: str | None, cest: str | None
    ) -> None:
        """NCM/CEST da nota do fornecedor. So' preenche o que esta' vazio
        (o que a contadora conferiu vale mais) e ignora valor estranho:
        dado fiscal ruim nao pode impedir a entrada da mercadoria. CFOP e
        CSOSN da nota sao da venda DO FORNECEDOR, por isso nao servem."""

        mudou = False
        for campo, valor in (("ncm", ncm), ("cest", cest)):
            if not valor or getattr(produto, campo):
                continue
            try:
                setattr(produto, campo, _VALIDADORES[campo](valor))
                mudou = True
            except Exception:
                continue
        if mudou:
            db.commit()
