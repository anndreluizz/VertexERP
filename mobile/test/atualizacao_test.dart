// Aviso de versão nova, com um site falso neste computador.
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart' show sha256;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/atualizacao.dart';
import 'package:mobile/features/atualizacao/aviso_atualizacao.dart'
    show AvisoAtualizacao;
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
    await a.atualizar();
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

  testWidgets('cartão: aviso, andamento e erro', (t) async {
    t.view.physicalSize = const Size(360, 640);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    canal(null); // aqui só a tela
    final a = nova();
    await t.pumpWidget(
      MaterialApp(
        theme: VertexTheme.claro,
        home: Scaffold(
          body: ListView(children: [AvisoAtualizacao(de: a)]),
        ),
      ),
    );
    expect(find.text('Atualizar'), findsNothing);
    a.nova = NovaVersao.ler(_aviso());
    a.notifyListeners();
    await t.pump();
    expect(find.text('Tem versão nova: 9.0.0'), findsOneWidget);
    expect(find.text('• Coisa nova'), findsOneWidget);
    expect(find.text('Atualizar'), findsOneWidget);
    a.progresso = 0.4;
    a.notifyListeners();
    await t.pump();
    expect(find.textContaining('40%'), findsOneWidget);
    expect(find.text('Atualizar'), findsNothing);
    a
      ..progresso = null
      ..erro = 'Falhou.'
      ..notifyListeners();
    await t.pump();
    expect(find.text('Tentar de novo'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
