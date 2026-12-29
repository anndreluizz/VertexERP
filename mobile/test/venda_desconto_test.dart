// Desconto na venda pelo celular, com um servidor falso.
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/api_client.dart';
import 'package:mobile/core/providers.dart';
import 'package:mobile/core/sessao_controller.dart';
import 'package:mobile/core/vertex_storage.dart';
import 'package:mobile/features/vender/pagamento_screen.dart';
import 'package:mobile/features/vender/venda_logica.dart';
import 'package:mobile/features/vender/vender_provider.dart';
import 'package:mobile/models/usuario.dart';

class _SemServidor extends VertexStorage {
  @override
  Future<String?> lerServidor() async => null;
}

class _Sessao extends SessaoController {
  _Sessao(ApiClient api, this._permissoes) : super(api, _SemServidor());

  final List<String> _permissoes;

  @override
  set state(SessaoState _) => super.state = SessaoState(
    status: StatusSessao.logado,
    usuario: Usuario(
      id: 1,
      nome: 'Bia',
      email: 'b@b',
      ativo: true,
      admin: false,
      permissoes: _permissoes,
    ),
  );
}

class _Carrinho extends CarrinhoController {
  _Carrinho() {
    state = const [
      ItemCarrinho(produtoId: 1, nome: 'Tilápia', preco: 10000, qtd: 2),
    ];
  }
}

Future<List<RequestOptions>> _abrir(
  WidgetTester t, {
  List<String> permissoes = const [],
}) async {
  t.view.physicalSize = const Size(1080, 2400);
  t.view.devicePixelRatio = 2.5;
  addTearDown(t.view.reset);
  final vendas = <RequestOptions>[];
  final api = ApiClient();
  api.dio.options.baseUrl = 'http://teste';
  api.dio.interceptors.clear();
  api.dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (o, h) {
        if (o.method == 'POST') vendas.add(o);
        h.resolve(
          Response(
            requestOptions: o,
            statusCode: 200,
            data: o.method == 'GET' ? <Object>[] : {'id': 9},
          ),
        );
      },
    ),
  );
  await t.pumpWidget(
    ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        sessaoControllerProvider.overrideWith((_) => _Sessao(api, permissoes)),
        carrinhoProvider.overrideWith((_) => _Carrinho()),
      ],
      // no app a sessão já está carregada quando se chega ao pagamento
      child: Consumer(
        builder: (_, ref, filho) {
          ref.watch(sessaoControllerProvider);
          return filho!;
        },
        child: const MaterialApp(home: PagamentoScreen()),
      ),
    ),
  );
  await t.pumpAndSettle();
  return vendas;
}

Future<void> _desconto(WidgetTester t, String valor, {bool pct = false}) async {
  await t.tap(find.textContaining(RegExp('(Dar|Mudar) desconto')));
  await t.pumpAndSettle();
  if (pct) {
    await t.tap(find.text('Em %'));
    await t.pumpAndSettle();
  }
  await t.enterText(find.byType(TextField).last, valor);
  await t.pump();
  await t.tap(find.text('Aplicar desconto'));
  await t.pumpAndSettle();
}

void main() {
  test('limite de 10% arredonda como o servidor', () {
    expect(descontoLivre(20000), 2000);
    expect(descontoLivre(1385), 139); // 1,385 -> 1,39
    expect(descontoLivre(1384), 138);
    for (var s = 1; s < 3000; s++) {
      expect(descontoPorPercentual(s, 10), descontoLivre(s));
    }
  });

  test('recusa acima do limite, igual ao total e aceita com permissão', () {
    expect(
      () => validarDesconto(20000, 2001, semLimite: false),
      throwsA(isA<ErroVenda>()),
    );
    expect(
      () => validarDesconto(20000, 20000, semLimite: true),
      throwsA(isA<ErroVenda>()),
    );
    validarDesconto(20000, 2000, semLimite: false);
    validarDesconto(20000, 9000, semLimite: true);
  });

  testWidgets('10% de R\$ 200 cobra R\$ 180 e vai para o servidor', (t) async {
    final vendas = await _abrir(t);
    await _desconto(t, '10', pct: true);
    expect(find.text('Subtotal'), findsOneWidget);

    await t.tap(find.text('Adicionar pagamento'));
    await t.pumpAndSettle();
    await t.tap(find.text('Concluir venda'));
    await t.pump(const Duration(seconds: 1));
    await t.pump(const Duration(seconds: 1));

    final corpo = vendas.single.data as Map<String, dynamic>;
    expect(corpo['desconto'], 20.0);
    expect(corpo['itens'][0]['valor_unitario'], 100.0);
    expect(corpo.containsKey('troco'), isFalse);
    expect(find.text('Desconto dado'), findsOneWidget);
  });

  testWidgets('sem permissão, acima de 10% avisa e não aplica', (t) async {
    await _abrir(t);
    await _desconto(t, '50');
    expect(find.textContaining('precisa de autorização'), findsOneWidget);
    expect(find.text('Aplicar desconto'), findsOneWidget);
  });

  testWidgets('com permissão passa de 10%', (t) async {
    await _abrir(t, permissoes: ['vendas.alterar_preco']);
    await _desconto(t, '50');
    expect(find.text('Mudar desconto'), findsOneWidget);
  });

  testWidgets('mudar o desconto refaz os pagamentos lançados', (t) async {
    await _abrir(t);
    await t.tap(find.text('Adicionar pagamento'));
    await t.pumpAndSettle();
    expect(find.text('Tudo pago'), findsOneWidget);
    await _desconto(t, '15');
    expect(find.text('Tudo pago'), findsNothing);
    expect(find.text('185,00'), findsOneWidget); // valor sugerido de novo
  });
}
