import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/vender/venda_logica.dart';
import 'package:mobile/features/vender/vender_provider.dart';

const _item = ItemCarrinho(produtoId: 1, nome: 'A', preco: 10000, qtd: 1);

void main() {
  test('pagamentos somem quando o carrinho muda', () {
    final c = ProviderContainer();
    addTearDown(c.dispose);
    c.read(carrinhoProvider.notifier).state = const [_item];
    c.read(pagamentosProvider.notifier).state = const [
      Pagamento(forma: Forma.pix, valor: 10000),
    ];
    expect(c.read(pagamentosProvider), isNotEmpty);

    c.read(carrinhoProvider.notifier).state = [_item.comQtd(2)];
    expect(c.read(pagamentosProvider), isEmpty);
  });

  test('chave da venda muda com o conteúdo, mas não a cada leitura', () {
    final c = ProviderContainer();
    addTearDown(c.dispose);
    c.read(carrinhoProvider.notifier).state = const [_item];
    final a = c.read(chaveVendaProvider);
    expect(c.read(chaveVendaProvider), a);

    c.read(carrinhoProvider.notifier).state = [_item.comQtd(2)];
    expect(c.read(chaveVendaProvider), isNot(a));
  });

  test('montarVenda recusa pagamentos que passam do total', () {
    expect(
      () => montarVenda(
        itens: [_item.comQtd(1)],
        pagamentos: const [
          Pagamento(forma: Forma.pix, valor: 4000),
          Pagamento(
            forma: Forma.dinheiro,
            valor: 8000,
            recebido: 8000,
            troco: 0,
          ),
        ],
        chave: 'k',
      ),
      throwsA(isA<ErroVenda>()),
    );
  });
}
