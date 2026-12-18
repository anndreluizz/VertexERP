import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/vender/venda_logica.dart';

// Valores em centavos, igual ao protótipo (prototipo/logica.js).
void main() {
  const total = 20000; // R$ 200,00

  test('total do carrinho soma preço × quantidade', () {
    final itens = [
      const ItemCarrinho(produtoId: 1, nome: 'Tilápia', preco: 2490, qtd: 2),
      const ItemCarrinho(produtoId: 2, nome: 'Anzol', preco: 650, qtd: 1),
    ];
    expect(totalCarrinho(itens), 5630);
  });

  test(
    'R\$ 200: R\$ 50 em dinheiro (recebeu R\$ 60) + R\$ 150 no crediário',
    () {
      var pg = adicionarPagamento(
        total,
        [],
        const Pagamento(forma: Forma.dinheiro, valor: 5000, recebido: 6000),
      );
      expect(pg.single.troco, 1000);
      expect(faltaPagar(total, pg), 15000);

      pg = adicionarPagamento(
        total,
        pg,
        const Pagamento(forma: Forma.crediario, valor: 15000, clienteId: 7),
      );
      expect(faltaPagar(total, pg), 0);

      final json = montarVenda(
        itens: const [
          ItemCarrinho(produtoId: 1, nome: 'x', preco: 20000, qtd: 1),
        ],
        pagamentos: pg,
        chave: 'chave-12345678',
      );
      expect(json['forma_pagamento'], 'DINHEIRO');
      expect(json['forma_pagamento_2'], 'PRAZO');
      expect(json['valor_forma_2'], 150.0);
      expect(json['troco'], 10.0);
      expect(json['cliente_id'], 7);
      expect(json['chave_idempotencia'], 'chave-12345678');
      expect(json['itens'], [
        {'produto_id': 1, 'quantidade': 1, 'valor_unitario': 200.0},
      ]);
    },
  );

  test('R\$ 100 no Pix + R\$ 100 em dinheiro', () {
    var pg = adicionarPagamento(
      total,
      [],
      const Pagamento(forma: Forma.pix, valor: 10000),
    );
    pg = adicionarPagamento(
      total,
      pg,
      const Pagamento(forma: Forma.dinheiro, valor: 10000, recebido: 10000),
    );
    expect(faltaPagar(total, pg), 0);
    final json = montarVenda(
      itens: const [
        ItemCarrinho(produtoId: 1, nome: 'x', preco: 20000, qtd: 1),
      ],
      pagamentos: pg,
      chave: 'chave-12345678',
    );
    expect(json['forma_pagamento'], 'PIX');
    expect(json['forma_pagamento_2'], 'DINHEIRO');
    expect(json['valor_forma_2'], 100.0);
    expect(json.containsKey('troco'), isFalse);
    expect(json.containsKey('cliente_id'), isFalse);
  });

  test('pagamento único: sem segunda forma', () {
    final pg = adicionarPagamento(
      5000,
      [],
      const Pagamento(forma: Forma.pix, valor: 5000),
    );
    final json = montarVenda(
      itens: const [ItemCarrinho(produtoId: 1, nome: 'x', preco: 5000, qtd: 1)],
      pagamentos: pg,
      chave: 'chave-12345678',
    );
    expect(json['forma_pagamento'], 'PIX');
    expect(json.containsKey('forma_pagamento_2'), isFalse);
    expect(json.containsKey('valor_forma_2'), isFalse);
  });

  group('erros em português', () {
    void erro(Function() f, String trecho) => expect(
      f,
      throwsA(
        isA<ErroVenda>().having(
          (e) => e.mensagem,
          'mensagem',
          contains(trecho),
        ),
      ),
    );

    test('valor zero ou negativo', () {
      erro(
        () => adicionarPagamento(
          total,
          [],
          const Pagamento(forma: Forma.pix, valor: 0),
        ),
        'maior que zero',
      );
    });
    test('valor passa do que falta', () {
      erro(
        () => adicionarPagamento(
          total,
          [],
          const Pagamento(forma: Forma.pix, valor: 20001),
        ),
        'passa do que falta',
      );
    });
    test('dinheiro recebido menor que o valor', () {
      erro(
        () => adicionarPagamento(
          total,
          [],
          const Pagamento(forma: Forma.dinheiro, valor: 5000, recebido: 4000),
        ),
        'menor',
      );
    });
    test('crediário sem cliente', () {
      erro(
        () => adicionarPagamento(
          total,
          [],
          const Pagamento(forma: Forma.crediario, valor: 5000),
        ),
        'cliente',
      );
    });
    test('mesma forma duas vezes (limite do servidor)', () {
      final pg = adicionarPagamento(
        total,
        [],
        const Pagamento(forma: Forma.pix, valor: 5000),
      );
      erro(
        () => adicionarPagamento(
          total,
          pg,
          const Pagamento(forma: Forma.pix, valor: 5000),
        ),
        'diferente',
      );
    });
    test('terceira forma (limite do servidor)', () {
      var pg = adicionarPagamento(
        total,
        [],
        const Pagamento(forma: Forma.pix, valor: 5000),
      );
      pg = adicionarPagamento(
        total,
        pg,
        const Pagamento(forma: Forma.debito, valor: 5000),
      );
      erro(
        () => adicionarPagamento(
          total,
          pg,
          const Pagamento(forma: Forma.credito, valor: 5000),
        ),
        'duas formas',
      );
    });
    test('concluir sem pagar tudo', () {
      erro(
        () => montarVenda(
          itens: const [
            ItemCarrinho(produtoId: 1, nome: 'x', preco: 5000, qtd: 1),
          ],
          pagamentos: const [],
          chave: 'chave-12345678',
        ),
        'falta pagar',
      );
    });
  });
}
