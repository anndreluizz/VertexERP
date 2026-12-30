// Aviso de versão nova, com um site falso neste computador.
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart' show sha256;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/atualizacao.dart';
import 'package:mobile/features/atualizacao/aviso_atualizacao.dart'
    show AtualizacaoTela, AvisoAtualizacao;
import 'package:mobile/theme/vertex_theme.dart';

final _apk = List.generate(2500, (i) => i * 7 % 256);

Map<String, Object?> _aviso({int codigo = 9, String? soma}) => {
  'codigo': codigo,
  'versao': '9.0.0',
  'novidades': ['Coisa nova'],
  'tamanho': _apk.length,
  'sha256': soma ?? sha256.convert(_apk).toString(),
  'parte': 1000,
  'partes': ['a.001', 'a.002', 'a.003'],
};

void main() {
  final ligacao = TestWidgetsFlutterBinding.ensureInitialized();
  late HttpServer site;
  late Directory pasta;
  late Map<String, Object?> aviso;
  late Set<String> falham;
  final pedidos = <String>[], instalados = <String>[];

  void canal(Future<Object?> Function(MethodCall)? f) => ligacao
      .defaultBinaryMessenger
      .setMockMethodCallHandler(Atualizacao.canal, f);

  setUp(() async {
    HttpOverrides.global = null; // o teste usa a rede de verdade, só local
    aviso = _aviso();
    falham = {};
    pedidos.clear();
    instalados.clear();
    pasta = Directory.systemTemp.createTempSync('atualizacao');
    canal((c) async {
      if (c.method == 'instalar') {
        instalados.add(c.arguments as String);
        return null;
      }
      return {'codigo': 5, 'versao': '1.0.0', 'pasta': '${pasta.path}/baixa'};
    });
    site = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    site.listen((p) async {
      final nome = p.uri.pathSegments.last;
      pedidos.add(nome);
      if (falham.contains(nome)) {
        p.response.statusCode = 503;
      } else if (nome == 'loja.json') {
        p.response.add(utf8.encode(jsonEncode(aviso)));
      } else {
        final i = int.parse(nome.split('.').last) - 1;
        p.response.add(_apk.skip(i * 1000).take(1000).toList());
      }
      await p.response.close();
    });
  });
  tearDown(() async {
    canal(null);
    await site.close(force: true);
    pasta.deleteSync(recursive: true);
  });
  Atualizacao nova() =>
      Atualizacao('loja', servidor: 'http://127.0.0.1:${site.port}');

  test('avisa só quando a versão é maior', () async {
    final a = nova();
    expect(await a.conferir(), isTrue);
    expect(a.nova?.versao, '9.0.0');
    expect(a.instalada, '1.0.0');
    await a.conferir();
    expect(pedidos, ['loja.json'], reason: 'não pergunta toda hora');

    aviso = _aviso(codigo: 5);
    await a.conferir(agora: true);
    expect(a.nova, isNull);
  });

  test('sem internet ou aviso estragado: fica quieto', () async {
    falham = {'loja.json'};
    final a = nova();
    expect(await a.conferir(), isFalse);
    falham = {};
    for (final (campo, valor) in [
      ('partes', ['../x', 'a', 'b']),
      ('partes', ['a']),
      ('tamanho', 0),
      ('sha256', 'curto'),
      ('codigo', '9'),
    ]) {
      aviso = _aviso()..[campo] = valor;
      expect(await a.conferir(), isFalse, reason: campo);
    }
    expect(a.nova, isNull);
  });

  test('baixa, confere e abre a instalação; não baixa duas vezes', () async {
    final a = nova();
    final andamento = <double>[];
    a.addListener(() => andamento.add(a.progresso ?? 1));
    await a.atualizar();
    expect(andamento, [...andamento]..sort(), reason: 'a barra só avança');
    expect(a.baixada, isTrue);
    expect(a.erro, isNull);
    expect(a.progresso, isNull);
    expect(File(instalados.single).readAsBytesSync(), _apk);
    pedidos.clear();
    await a.atualizar();
    expect(instalados, hasLength(2));
    expect(pedidos, ['loja.json']);
  });

  test('a internet cai: continua de onde parou', () async {
    falham = {'a.003'};
    final a = nova();
    await a.atualizar();
    expect(a.erro, contains('continua de onde parou'));
    expect(instalados, isEmpty);
    falham = {};
    pedidos.clear();
    await a.atualizar();
    expect(pedidos, ['loja.json', 'a.003']);
    expect(File(instalados.single).readAsBytesSync(), _apk);
  });

  test('arquivo trocado no caminho nunca chega à instalação', () async {
    aviso = _aviso(soma: '0' * 64);
    final a = nova();
    await a.atualizar();
    expect(instalados, isEmpty);
    expect(a.erro, contains('não chegou inteiro'));
    aviso = _aviso();
    await a.atualizar();
    expect(instalados, hasLength(1));
  });

  test('limpa o download da versão antiga', () async {
    final velho = File('${pasta.path}/baixa/8.apk')
      ..createSync(recursive: true);
    await nova().atualizar();
    expect(velho.existsSync(), isFalse);
  });

  testWidgets('com outra tela aberta, espera voltar para o início', (t) async {
    canal(null);
    final a = _Pronta();
    final n = a.nova;
    a.nova = null;
    await t.pumpWidget(
      MaterialApp(
        theme: VertexTheme.claro,
        home: Scaffold(body: AvisoAtualizacao(de: a)),
      ),
    );
    final telas = t.state<NavigatorState>(find.byType(Navigator));
    telas.push(MaterialPageRoute<void>(builder: (_) => const Text('venda')));
    await t.pumpAndSettle();
    a.nova = n;
    a.muda();
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsNothing);
    telas.pop();
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsOneWidget);
  });

  testWidgets('tela cheia: obrigatória, trava baixando, só tem saída no erro', (
    t,
  ) async {
    t.view.physicalSize = const Size(360, 640);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    canal(null); // aqui só a tela
    final a = _Pronta();
    var naFrente = false;
    Widget app(Key k) => MaterialApp(
      theme: VertexTheme.claro,
      home: Scaffold(
        body: ListView(
          children: [AvisoAtualizacao(key: k, de: a, naFrente: naFrente)],
        ),
      ),
    );
    await t.pumpWidget(app(const Key('1')));
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsNothing, reason: 'outra aba');
    expect(find.text('Tem versão nova: 9.0.0'), findsOneWidget);

    naFrente = true; // voltou para o início
    await t.pumpWidget(app(const Key('1')));
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsOneWidget);
    expect(find.text('Coisa nova'), findsOneWidget);

    expect(find.text('Continuar sem atualizar'), findsNothing);
    await t.binding.handlePopRoute();
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsOneWidget, reason: 'obrigatória');

    await t.tap(find.text('Atualizar'));
    a.muda(progresso: 0.4);
    await t.pump();
    expect(find.textContaining('40%'), findsOneWidget);
    expect(find.text('Continuar sem atualizar'), findsNothing);
    await t.binding.handlePopRoute();
    await t.pump(const Duration(seconds: 1));
    expect(find.byType(AtualizacaoTela), findsOneWidget, reason: 'travada');

    a.muda(baixada: true);
    await t.pump();
    expect(find.text('Instalar'), findsOneWidget);

    a.muda(erro: 'Falhou.');
    await t.pump();
    expect(find.text('Falhou.'), findsOneWidget);
    expect(find.text('Tentar de novo'), findsOneWidget);
    await t.tap(find.text('Continuar sem atualizar'));
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsNothing);

    await t.pumpWidget(app(const Key('3')));
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsNothing, reason: 'já ofereceu');
    a.muda();
    await t.pump();
    await t.tap(find.text('Atualizar'));
    await t.pumpAndSettle();
    expect(find.byType(AtualizacaoTela), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}

/// Já achou a versão nova; o teste manda no andamento.
class _Pronta extends Atualizacao {
  _Pronta() : super('loja') {
    nova = NovaVersao.ler(_aviso());
  }

  @override
  Future<bool> conferir({bool agora = false}) async => true;

  @override
  Future<void> atualizar() async {}

  void muda({double? progresso, String? erro, bool baixada = false}) {
    this
      ..progresso = progresso
      ..erro = erro
      ..baixada = baixada
      ..notifyListeners();
  }
}
