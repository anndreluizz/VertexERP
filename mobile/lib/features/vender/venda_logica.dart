import '../../core/formatadores.dart';

/// Regras da venda no celular -- espelham prototipo/logica.js.
/// Dinheiro sempre em CENTAVOS (int): nada de erro de ponto flutuante.

enum Forma {
  dinheiro('DINHEIRO', 'Dinheiro'),
  pix('PIX', 'Pix'),
  debito('DEBITO', 'Débito'),
  credito('CREDITO', 'Crédito'),
  crediario('PRAZO', 'Crediário');

  const Forma(this.codigo, this.rotulo);

  /// Valor do enum FormaPagamento do servidor.
  final String codigo;
  final String rotulo;
}

class ErroVenda implements Exception {
  const ErroVenda(this.mensagem);
  final String mensagem;

  @override
  String toString() => mensagem;
}

class ItemCarrinho {
  const ItemCarrinho({
    required this.produtoId,
    required this.nome,
    required this.preco,
    required this.qtd,
    this.estoque,
  });

  final int produtoId;
  final String nome;

  /// centavos
  final int preco;
  final int qtd;

  /// estoque atual (para não deixar passar dele); null = sem limite conhecido
  final num? estoque;

  ItemCarrinho comQtd(int nova) => ItemCarrinho(
    produtoId: produtoId,
    nome: nome,
    preco: preco,
    qtd: nova,
    estoque: estoque,
  );
}

class Pagamento {
  const Pagamento({
    required this.forma,
    required this.valor,
    this.recebido,
    this.troco,
    this.clienteId,
  });

  final Forma forma;

  /// centavos que abatem o total
  final int valor;

  /// dinheiro: quanto o cliente deu (centavos)
  final int? recebido;
  final int? troco;
  final int? clienteId;
}

int totalCarrinho(List<ItemCarrinho> itens) =>
    itens.fold(0, (soma, i) => soma + i.preco * i.qtd);

/// Desconto que qualquer vendedor pode dar (10%), com o mesmo
/// arredondamento do servidor (venda_service.DESCONTO_LIVRE).
int descontoLivre(int subtotal) => (subtotal + 5) ~/ 10;

int descontoPorPercentual(int subtotal, double percentual) =>
    (subtotal * percentual / 100).round();

/// Confere o desconto antes de cobrar o cliente (ou lança [ErroVenda]).
void validarDesconto(int subtotal, int desconto, {required bool semLimite}) {
  if (desconto < 0) throw const ErroVenda('Informe um desconto válido.');
  if (desconto > 0 && desconto >= subtotal) {
    throw const ErroVenda('O desconto precisa ser menor que o total da venda.');
  }
  if (!semLimite && desconto > descontoLivre(subtotal)) {
    throw ErroVenda(
      'Desconto acima de 10% precisa de autorização. '
      'Nesta venda você pode dar até ${_brl(descontoLivre(subtotal))}.',
    );
  }
}

int faltaPagar(int total, List<Pagamento> pagamentos) {
  final pago = pagamentos.fold(0, (soma, p) => soma + p.valor);
  return total - pago < 0 ? 0 : total - pago;
}

String _brl(int centavos) => formatarMoeda(centavos / 100);

/// Acrescenta um pagamento (ou lança [ErroVenda] em português).
/// Respeita o limite do servidor: no máximo 2 formas, e diferentes.
List<Pagamento> adicionarPagamento(
  int total,
  List<Pagamento> atuais,
  Pagamento novo,
) {
  if (novo.valor <= 0) {
    throw const ErroVenda('Informe um valor maior que zero.');
  }

  final falta = faltaPagar(total, atuais);
  if (novo.valor > falta) {
    throw ErroVenda('O valor passa do que falta pagar (${_brl(falta)}).');
  }

  if (atuais.length >= 2) {
    throw const ErroVenda('A venda aceita no máximo duas formas de pagamento.');
  }
  if (atuais.any((p) => p.forma == novo.forma)) {
    throw const ErroVenda(
      'A segunda forma de pagamento precisa ser diferente da primeira.',
    );
  }

  var guardado = novo;
  if (novo.forma == Forma.dinheiro) {
    final recebido = novo.recebido ?? novo.valor;
    if (recebido < novo.valor) {
      throw const ErroVenda('O valor recebido é menor que o valor a pagar.');
    }
    guardado = Pagamento(
      forma: Forma.dinheiro,
      valor: novo.valor,
      recebido: recebido,
      troco: recebido - novo.valor,
    );
  }
  if (novo.forma == Forma.crediario && novo.clienteId == null) {
    throw const ErroVenda('Escolha o cliente do crediário.');
  }

  return [...atuais, guardado];
}

double _reais(int centavos) => centavos / 100;

/// Corpo do `POST /vendas/`. A primeira forma é a principal e a segunda
/// (se houver) leva `valor_forma_2`; o servidor aplica o resto na principal.
Map<String, dynamic> montarVenda({
  required List<ItemCarrinho> itens,
  required List<Pagamento> pagamentos,
  required String chave,
  int desconto = 0,
}) {
  final total = totalCarrinho(itens) - desconto;
  if (itens.isEmpty) throw const ErroVenda('O carrinho está vazio.');

  final falta = faltaPagar(total, pagamentos);
  if (falta > 0) throw ErroVenda('Ainda falta pagar ${_brl(falta)}.');
  final pago = pagamentos.fold(0, (s, p) => s + p.valor);
  if (pago != total) {
    throw const ErroVenda('Os pagamentos não batem com o total. Refaça.');
  }

  final json = <String, dynamic>{
    'forma_pagamento': pagamentos.first.forma.codigo,
    'chave_idempotencia': chave,
    'itens': [
      for (final i in itens)
        {
          'produto_id': i.produtoId,
          'quantidade': i.qtd,
          'valor_unitario': _reais(i.preco),
        },
    ],
  };

  if (desconto > 0) json['desconto'] = _reais(desconto);

  if (pagamentos.length > 1) {
    json['forma_pagamento_2'] = pagamentos[1].forma.codigo;
    json['valor_forma_2'] = _reais(pagamentos[1].valor);
  }

  final troco = pagamentos.fold(0, (s, p) => s + (p.troco ?? 0));
  if (troco > 0) json['troco'] = _reais(troco);

  final cliente = pagamentos.where((p) => p.clienteId != null).firstOrNull;
  if (cliente != null) json['cliente_id'] = cliente.clienteId;

  return json;
}
