// Cancelar e devolver na tela da venda, com um servidor falso.
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/api_client.dart';
import 'package:mobile/core/providers.dart';
import 'package:mobile/core/sessao_controller.dart';
import 'package:mobile/core/vertex_storage.dart';
import 'package:mobile/features/vendas/venda_detalhe_screen.dart';
import 'package:mobile/models/usuario.dart';
import 'package:mobile/models/venda.dart';

class _SemServidor extends VertexStorage {
  @override
  Future<String?> lerServidor() async => null;
}

class _Sessao extends SessaoController {
  _Sessao(ApiClient api, this._permissoes) : super(api, _SemServidor());

  final List<String> _permissoes;

  // o controller real termina em "sem servidor": aqui sempre fica logado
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

Venda _venda(String status) => Venda.fromJson({
  'id': 7,
  'cliente_id': null,
  'data': '2026-12-29T10:00:00',
  'valor_total': 40.0,
  'desconto': 0,
  'status': status,
  'forma_pagamento': 'DINHEIRO',
  'itens': [
    {
      'id': 1,
      'produto_id': 10,
      'quantidade': 2,
      'valor_unitario': 20.0,
      'subtotal': 40.0,
    },
  ],
});

Future<List<RequestOptions>> _abrir(
  WidgetTester t, {
  required List<String> permissoes,
  String status = 'FINALIZADA',
  String? erro,
}) async {
  final pedidos = <RequestOptions>[];
  final api = ApiClient();
  api.dio.options.baseUrl = 'http://teste';
  api.dio.interceptors.clear();
  api.dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (o, h) {
        if (o.method != 'GET') pedidos.add(o);
        if (o.method != 'GET' && erro != null) {
          h.reject(
            DioException(
              requestOptions: o,
              type: DioExceptionType.badResponse,
              response: Response(
                requestOptions: o,
                statusCode: 400,
                data: {'detail': erro},
              ),
            ),
          );
          return;
        }
        h.resolve(
          Response(
            requestOptions: o,
            statusCode: 200,
            data: o.method == 'GET' ? <Object>[] : {'valor_total': 20.0},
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
      ],
      child: MaterialApp(
        home: Builder(
          builder: (c) => Scaffold(
            body: TextButton(
              onPressed: () => Navigator.of(c).push(
                MaterialPageRoute(
                  builder: (_) => VendaDetalheScreen(venda: _venda(status)),
                ),
              ),
              child: const Text('abrir'),
            ),
          ),
        ),
      ),
    ),
  );
  await t.tap(find.text('abrir'));
  await t.pumpAndSettle();
  return pedidos;
}

void main() {
  testWidgets('sem permissão ou já cancelada: sem botões', (t) async {
    await _abrir(t, permissoes: []);
    expect(find.text('Cancelar venda'), findsNothing);
    expect(find.text('Devolver itens'), findsNothing);
  });

  testWidgets('venda cancelada não oferece cancelar de novo', (t) async {
    await _abrir(
      t,
      permissoes: ['vendas.cancelar', 'vendas.devolver'],
      status: 'CANCELADA',
    );
    expect(find.text('Venda cancelada'), findsOneWidget);
    expect(find.text('Cancelar venda'), findsNothing);
    expect(find.text('Devolver itens'), findsNothing);
  });

  testWidgets('cancela com motivo e volta', (t) async {
    final pedidos = await _abrir(t, permissoes: ['vendas.cancelar']);
    await t.tap(find.text('Cancelar venda'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField), 'Errei o preço');
    await t.tap(find.widgetWithText(FilledButton, 'Cancelar venda'));
    await t.pumpAndSettle();

    expect(pedidos.single.method, 'DELETE');
    expect(pedidos.single.path, '/vendas/7');
    expect(pedidos.single.queryParameters, {'motivo': 'Errei o preço'});
    expect(find.text('Venda cancelada.'), findsOneWidget);
    expect(find.text('abrir'), findsOneWidget);
  });

  testWidgets('recusa do servidor aparece e a venda continua', (t) async {
    await _abrir(
      t,
      permissoes: ['vendas.cancelar'],
      erro: 'Não existe caixa aberto na loja dessa venda.',
    );
    await t.tap(find.text('Cancelar venda'));
    await t.pumpAndSettle();
    await t.tap(find.widgetWithText(FilledButton, 'Cancelar venda'));
    await t.pumpAndSettle();
    expect(find.textContaining('Não existe caixa aberto'), findsOneWidget);
  });

  testWidgets('devolve parte e recusa mais do que foi vendido', (t) async {
    t.view.physicalSize = const Size(1200, 2600);
    addTearDown(t.view.reset);
    final pedidos = await _abrir(t, permissoes: ['vendas.devolver']);
    await t.tap(find.text('Devolver itens'));
    await t.pumpAndSettle();

    final volta = find.widgetWithText(TextField, 'Volta');
    await t.enterText(volta, '3');
    await t.tap(find.text('Registrar devolução'));
    await t.pumpAndSettle();
    expect(find.textContaining('ainda pode voltar'), findsOneWidget);
    expect(pedidos, isEmpty);

    await t.enterText(volta, '1');
    await t.tap(find.text('Registrar devolução'));
    await t.pumpAndSettle();
    expect(pedidos.single.path, '/vendas/7/devolucoes');
    expect(pedidos.single.data, {
      'itens': [
        {'item_venda_id': 1, 'quantidade': 1.0},
      ],
      'forma_reembolso': 'DINHEIRO',
      'motivo': null,
    });
    expect(find.textContaining('registrada'), findsOneWidget);
  });
}
