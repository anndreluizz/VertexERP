// Pagar a mensalidade do Vertex pelo app, com um servidor falso.
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/api_client.dart';
import 'package:mobile/core/providers.dart';
import 'package:mobile/core/sessao_controller.dart';
import 'package:mobile/core/vertex_storage.dart';
import 'package:mobile/features/assinatura/assinatura_screen.dart';
import 'package:mobile/features/mais/mais_screen.dart';
import 'package:mobile/models/assinatura.dart';
import 'package:mobile/models/usuario.dart';

class _SemServidor extends VertexStorage {
  @override
  Future<String?> lerServidor() async => null;
}

class _Sessao extends SessaoController {
  _Sessao(ApiClient api, this._admin) : super(api, _SemServidor());

  final bool _admin;

  @override
  set state(SessaoState _) => super.state = SessaoState(
    status: StatusSessao.logado,
    usuario: Usuario(
      id: 1,
      nome: 'Bia',
      email: 'bia@loja.com',
      ativo: true,
      admin: _admin,
    ),
  );
}

Map<String, dynamic> _situacao(
  String situacao, {
  String? plano,
  String? renova,
  String vence = '2026-12-20',
  String? aviso,
}) => {
  'situacao': situacao,
  'plano': plano ?? 'TESTE',
  'renova': renova,
  'vence_em': vence,
  'aviso': aviso,
};

class _Servidor {
  _Servidor(this.situacao);

  Map<String, dynamic> situacao;
  String? recusa;
  final pedidos = <RequestOptions>[];

  Iterable<String> get rotas => pedidos.map((p) => p.path);

  ApiClient cliente() {
    final api = ApiClient();
    api.dio.options.baseUrl = 'http://teste';
    api.dio.interceptors.clear();
    api.dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (o, h) {
          if (o.method != 'GET') pedidos.add(o);
          if (o.path == '/licenca/assinar' && recusa != null) {
            h.reject(
              DioException(
                requestOptions: o,
                type: DioExceptionType.badResponse,
                response: Response(
                  requestOptions: o,
                  statusCode: 400,
                  data: {'detail': recusa},
                ),
              ),
            );
            return;
          }
          h.resolve(
            Response(
              requestOptions: o,
              statusCode: 200,
              data: switch (o.path) {
                '/licenca/planos' => {
                  'mensal': 100.0,
                  'anual': 1000.0,
                  'parcela': 90.0,
                },
                '/licenca/assinar' => {'url': 'https://asaas.teste/i/1'},
                '/configuracoes/' => {
                  'nome_loja': 'Loja da Bia',
                  'cnpj_cpf': '529.982.247-25',
                },
                final r when r.startsWith('/licenca/') => situacao,
                _ => <Object>[],
              },
            ),
          );
        },
      ),
    );
    return api;
  }
}

Future<void> _abrir(
  WidgetTester t,
  _Servidor s, {
  Widget tela = const AssinaturaScreen(),
  bool admin = true,
}) async {
  t.view.physicalSize = const Size(1080, 4000);
  t.view.devicePixelRatio = 2;
  addTearDown(t.view.reset);
  final api = s.cliente();
  await t.pumpWidget(
    ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        sessaoControllerProvider.overrideWith((_) => _Sessao(api, admin)),
      ],
      // no app a sessão existe desde o login, antes desta tela
      child: Consumer(
        builder: (_, ref, _) {
          ref.watch(sessaoControllerProvider);
          return MaterialApp(home: tela);
        },
      ),
    ),
  );
  await t.pumpAndSettle();
}

void main() {
  final abertos = <String>[];

  setUp(() {
    abertos.clear();
    TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.flutter.io/url_launcher'),
          (c) async {
            abertos.add((c.arguments as Map)['url'] as String);
            return true;
          },
        );
  });

  group('regras', () {
    Assinatura a(String s, {String? plano, String? renova, String? vence}) =>
        Assinatura.fromJson(
          _situacao(
            s,
            plano: plano,
            renova: renova,
            vence: vence ?? '2026-12-31',
          ),
        );
    final hoje = DateTime(2026, 12, 29, 22);

    test('dias grátis no singular, no plural e no último dia', () {
      String titulo(String v) => a('TESTE', vence: v).resumo(hoje: hoje).titulo;
      expect(titulo('2026-12-31'), 'Faltam 2 dias grátis');
      expect(titulo('2026-12-30'), 'Falta 1 dia grátis');
      expect(titulo('2026-12-29'), 'Hoje é o último dia grátis');
    });

    test('botão de cada plano', () {
      expect(a('TESTE').acao(Plano.mensal), 'Assinar');
      final atrasada = a('ATRASADA', plano: 'MENSAL', renova: 'MENSAL');
      expect(atrasada.acao(Plano.mensal), 'Pagar agora');
      expect(atrasada.acao(Plano.anual), 'Trocar para este');
      final cancelada = a('ATIVA', plano: 'MENSAL');
      expect(cancelada.acao(Plano.mensal), 'Reativar');
      expect(cancelada.acao(Plano.anual), 'Assinar');
      final trocando = a('ATIVA', plano: 'MENSAL', renova: 'ANUAL');
      expect(trocando.acao(Plano.mensal), 'Continuar neste');
    });

    test('12x em dia só oferece renovar perto do fim', () {
      String? acao(String v) => a(
        'ATIVA',
        plano: 'PARCELADO',
        vence: v,
      ).acao(Plano.parcelado, hoje: hoje);
      expect(acao('2027-06-01'), isNull);
      expect(acao('2027-01-10'), 'Renovar');
    });

    test('vitalícia e sem cobrança não têm planos', () {
      expect(a('ISENTA', plano: 'VITALICIO').temMensalidade, isFalse);
      expect(a('DESLIGADA').temMensalidade, isFalse);
    });

    test('pagamento adiantado também é percebido', () {
      final antes = a('ATIVA', plano: 'MENSAL', renova: 'MENSAL');
      expect(antes.pagouDepoisDe(antes), isFalse);
      expect(
        a(
          'ATIVA',
          plano: 'MENSAL',
          renova: 'MENSAL',
          vence: '2027-01-31',
        ).pagouDepoisDe(antes),
        isTrue,
      );
    });
  });

  testWidgets('paga a mensalidade vencida e o app percebe sozinho', (t) async {
    final s = _Servidor(
      _situacao('ATRASADA', plano: 'MENSAL', renova: 'MENSAL'),
    );
    await _abrir(t, s);
    await t.tap(find.text('Pagar agora'));
    await t.pumpAndSettle();
    expect(find.text('Loja da Bia'), findsOneWidget);
    expect(find.text('bia@loja.com'), findsOneWidget);
    await t.tap(find.text('Ir para o pagamento'));
    await t.pumpAndSettle();

    expect(s.pedidos.single.data, {
      'plano': 'MENSAL',
      'nome': 'Loja da Bia',
      'cpf_cnpj': '52998224725',
      'email': 'bia@loja.com',
    });
    expect(abertos, ['https://asaas.teste/i/1']);
    expect(find.text('Aguardando o pagamento'), findsOneWidget);

    await t.pump(const Duration(seconds: 5));
    await t.pumpAndSettle();
    expect(find.text('Pagamento confirmado'), findsNothing);

    s.situacao = _situacao(
      'ATIVA',
      plano: 'MENSAL',
      renova: 'MENSAL',
      vence: '2027-01-20',
    );
    await t.pump(const Duration(seconds: 5));
    await t.pumpAndSettle();
    expect(find.text('Pagamento confirmado'), findsOneWidget);
    await t.tap(find.text('Continuar'));
    await t.pumpAndSettle();
    expect(find.text('Aguardando o pagamento'), findsNothing);

    final feitos = s.pedidos.length;
    await t.pump(const Duration(seconds: 30));
    expect(s.pedidos.length, feitos, reason: 'parou de perguntar');
  });

  testWidgets('dado errado não sai do celular; recusa aparece', (t) async {
    final s = _Servidor(_situacao('TESTE'))..recusa = 'CPF recusado.';
    await _abrir(t, s);
    await t.tap(find.text('Assinar').first);
    await t.pumpAndSettle();
    final cpf = find.widgetWithText(TextField, 'CPF ou CNPJ');
    await t.enterText(cpf, '123');
    await t.tap(find.text('Ir para o pagamento'));
    await t.pumpAndSettle();
    expect(find.text('Confira o CPF ou CNPJ.'), findsOneWidget);
    expect(s.pedidos, isEmpty);

    await t.enterText(cpf, '52998224725');
    await t.tap(find.text('Ir para o pagamento'));
    await t.pumpAndSettle();
    expect(find.text('CPF recusado.'), findsOneWidget);
    expect(abertos, isEmpty);
  });

  testWidgets('trocar de plano pergunta antes e não cria outra', (t) async {
    final s = _Servidor(_situacao('ATIVA', plano: 'MENSAL', renova: 'MENSAL'));
    await _abrir(t, s);
    await t.tap(find.text('Trocar para este').first);
    await t.pumpAndSettle();
    await t.tap(find.text('Cancelar'));
    await t.pumpAndSettle();
    expect(s.pedidos, isEmpty);

    await t.tap(find.text('Trocar para este').first);
    await t.pumpAndSettle();
    s.situacao = _situacao('ATIVA', plano: 'MENSAL', renova: 'ANUAL');
    await t.tap(find.text('Trocar de plano'));
    await t.pumpAndSettle();
    expect(s.rotas, ['/licenca/trocar']);
    expect(s.pedidos.single.data, {'plano': 'ANUAL'});
    expect(find.text('Próximo plano'), findsOneWidget);
  });

  testWidgets('cancelar pergunta antes', (t) async {
    final s = _Servidor(_situacao('ATIVA', plano: 'MENSAL', renova: 'MENSAL'));
    await _abrir(t, s);
    await t.tap(find.text('Cancelar assinatura'));
    await t.pumpAndSettle();
    await t.tap(find.text('Manter'));
    await t.pumpAndSettle();
    expect(s.pedidos, isEmpty);

    await t.tap(find.text('Cancelar assinatura'));
    await t.pumpAndSettle();
    s.situacao = _situacao('ATIVA', plano: 'MENSAL');
    await t.tap(find.text('Cancelar assinatura').last);
    await t.pumpAndSettle();
    expect(s.rotas, ['/licenca/cancelar']);
    expect(find.text('Cancelar assinatura'), findsNothing);
  });

  testWidgets('loja vitalícia não vê planos nem botão de pagar', (t) async {
    await _abrir(t, _Servidor(_situacao('ISENTA', plano: 'VITALICIO')));
    expect(find.text('Tudo liberado, para sempre'), findsOneWidget);
    expect(find.text('Planos'), findsNothing);
    expect(find.byType(OutlinedButton), findsNothing);
  });

  testWidgets('no menu, só o administrador vê a assinatura', (t) async {
    final s = _Servidor(_situacao('ATRASADA', aviso: 'Venceu ontem.'));
    await _abrir(t, s, tela: const MaisScreen(), admin: false);
    expect(find.text('Assinatura do Vertex'), findsNothing);
  });

  testWidgets('no menu do administrador aparece o aviso', (t) async {
    final s = _Servidor(_situacao('ATRASADA', aviso: 'Venceu ontem.'));
    await _abrir(t, s, tela: const MaisScreen());
    expect(find.text('Assinatura do Vertex'), findsOneWidget);
    expect(find.text('Venceu ontem.'), findsOneWidget);
  });
}
