"""Formatação de valores pro padrão brasileiro na interface -- em
nenhum lugar da tela um valor em dinheiro deveria aparecer como
"R$ 2220.00" (ponto), sempre "R$ 2.220,00" (milhar com ponto, decimal
com vírgula)."""


def formatar_moeda(valor, com_simbolo=True):
    """1234.5 -> "R$ 1.234,50" (ou "1.234,50" com com_simbolo=False)."""

    texto = f"{float(valor or 0):,.2f}"

    # o :,.2f do Python usa o padrao americano (1,234.50) -- troca pro
    # brasileiro trocando os separadores via um marcador temporario,
    # pra nao vira "1.234.50" trocando os dois de uma vez só
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")

    return f"R$ {texto}" if com_simbolo else texto


# nome legivel das formas de pagamento (enum do backend) -- telas e recibos
NOMES_FORMA = {
    "DINHEIRO": "Dinheiro",
    "PIX": "Pix",
    "DEBITO": "Débito",
    "CREDITO": "Crédito",
    "BOLETO": "Boleto",
    "PRAZO": "Fiado",
    "CARTAO": "Cartão",
    "TRANSFERENCIA": "Transferência",
    "CHEQUE": "Cheque",
}


def linhas_resumo_caixa(resumo):
    """Linhas do resumo de um turno, na mesma ordem da tela de Caixa:
    o que fica na gaveta e o que entrou fora dela (PIX/cartão), com o
    fiado recebido separado por forma. Usado no extrato e no cupom do
    fechamento e em Caixas anteriores. Linhas que só existem em caixa
    antigo (boleto saindo da gaveta) ou forma rara somem quando zeradas.
    Devolve [(rótulo, valor)]."""

    def v(chave):
        return float(resumo.get(chave, 0) or 0)

    linhas = [
        ("Troco inicial", v("saldo_inicial")),
        ("Vendas em dinheiro", v("vendas_dinheiro")),
        ("Fiado recebido em dinheiro", v("recebimentos_fiado_dinheiro")),
        ("Suprimentos", v("suprimentos")),
        ("Sangrias", -v("sangrias")),
        ("Contas pagas (boleto)", -v("contas_pagas_caixa")),
        ("Vendas PIX", v("vendas_pix")),
        ("Fiado recebido no PIX", v("recebimentos_fiado_pix")),
        ("Vendas cartão", v("vendas_cartao")),
        ("Fiado recebido no cartão", v("recebimentos_fiado_cartao")),
        ("Fiado recebido (outras formas)", v("recebimentos_fiado_outros")),
    ]
    opcionais = {"Contas pagas (boleto)", "Fiado recebido (outras formas)"}
    return [(r, x) for r, x in linhas if r not in opcionais or abs(x) >= 0.01]


def nome_forma(codigo):
    return NOMES_FORMA.get(codigo, codigo)


def ler_moeda(texto):
    """Texto digitado/preenchido -> float. Aceita "1.234,50", "1234,50",
    "R$ 50", "12.5" e "1.000" (mil). Levanta ValueError se nao for numero.
    Antes cada tela fazia float(t.replace(",", ".")) e "1.234,50" -- o que
    o proprio formatar_moeda escreve no campo -- dava "valor invalido"."""
    t = str(texto or "").replace("R$", "").replace(" ", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1 or (t.count(".") == 1 and len(t.split(".")[1]) == 3):
        t = t.replace(".", "")
    return float(t)


def eh_fracionado(unidade):
    """Produto vendido por peso/volume (aceita 0,350)."""

    return (unidade or "UN").upper() in ("KG", "L")


def formatar_quantidade(valor, unidade="UN"):
    """2 -> "2"; KG -> "0,350 kg"; L -> "1,500 L"."""

    valor = float(valor or 0)

    if eh_fracionado(unidade):
        sufixo = "kg" if unidade.upper() == "KG" else "L"
        return f"{valor:.3f}".replace(".", ",") + f" {sufixo}"

    if valor == int(valor):
        return str(int(valor))
    return f"{valor:g}".replace(".", ",")


def subtotal_item(preco, quantidade):
    """preco x quantidade arredondado no centavo (meio pra cima), igual
    o backend grava -- 0,347 kg x 39,90 = 13,85."""

    from decimal import ROUND_HALF_UP, Decimal

    valor = Decimal(str(preco)) * Decimal(str(quantidade))
    return float(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def formatar_quando(data, agora=None):
    """"agora", "há 5 min", "há 3 h", "ontem 14:30" ou "12/12/2026 14:30" --
    sem segundos. So' pra tela; exportacao/impressao usa data completa."""
    from datetime import datetime

    agora = agora or datetime.now()
    if data.tzinfo is not None and agora.tzinfo is None:
        data = data.astimezone().replace(tzinfo=None)
    diff = agora - data
    minutos = int(diff.total_seconds() // 60)
    if minutos < 1:
        return "agora"
    if minutos < 60:
        return f"há {minutos} min"
    hora = data.strftime("%H:%M")
    dias = (agora.date() - data.date()).days
    if dias == 0:
        return f"há {minutos // 60} h"
    if dias == 1:
        return f"ontem {hora}"
    return data.strftime("%d/%m/%Y ") + hora
