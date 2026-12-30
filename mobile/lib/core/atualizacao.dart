// Aviso de versão nova: o app pergunta ao site se saiu outra, baixa em partes,
// confere o arquivo e abre a instalação do Android. O Android só troca o app
// se a chave de assinatura for a mesma, então os dados continuam lá.
//
// Este arquivo é igual no Vertex Lite e no app do Vertex ERP.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data' show BytesBuilder;

import 'package:crypto/crypto.dart' show sha256;
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

const _servidorPadrao = String.fromEnvironment(
  'ATUALIZACAO',
  defaultValue: 'https://apps.vertexerp.workers.dev',
);
const _intervalo = Duration(hours: 6);
const _maximo = 300 * 1024 * 1024;

class NovaVersao {
  const NovaVersao({
    required this.codigo,
    required this.versao,
    required this.novidades,
    required this.tamanho,
    required this.sha256,
    required this.parte,
    required this.partes,
  });

  final int codigo; // versionCode do Android: só cresce
  final String versao, sha256;
  final List<String> novidades, partes;
  final int tamanho, parte; // em bytes; toda parte tem [parte], menos a última

  String get megas => '${(tamanho / (1024 * 1024)).ceil()} MB';

  static NovaVersao ler(Object? j) {
    if (j
        case {
          'codigo': final int codigo,
          'versao': final String versao,
          'novidades': final List<Object?> novidades,
          'tamanho': final int tamanho,
          'sha256': final String soma,
          'parte': final int parte,
          'partes': final List<Object?> partes,
        }
        when tamanho > 0 &&
            tamanho <= _maximo &&
            parte > 0 &&
            partes.length == (tamanho / parte).ceil() &&
            RegExp(r'^[0-9a-f]{64}$').hasMatch(soma) &&
            partes.every(
              (p) => p is String && RegExp(r'^[\w.-]+$').hasMatch(p),
            )) {
      return NovaVersao(
        codigo: codigo,
        versao: versao,
        novidades: novidades.whereType<String>().toList(),
        tamanho: tamanho,
        sha256: soma,
        parte: parte,
        partes: partes.cast<String>(),
      );
    }
    throw const FormatException('aviso de versão inválido');
  }
}

class Atualizacao extends ChangeNotifier {
  Atualizacao(this.app, {this.servidor = _servidorPadrao});

  final String app, servidor;
  static const canal = MethodChannel('vertex/atualizacao');

  NovaVersao? nova;
  String instalada = '';
  double? progresso; // nulo = não está baixando
  String? erro;
  bool baixada = false; // já abriu a instalação do Android
  int? oferecida; // versão que já apareceu em tela cheia desde que o app abriu
  DateTime? _conferida;
  bool _conferindo = false;

  /// Devolve falso se não deu para saber. Sem internet não incomoda ninguém.
  Future<bool> conferir({bool agora = false}) async {
    if (_conferindo || progresso != null) return true;
    final ultima = _conferida;
    if (!agora &&
        ultima != null &&
        DateTime.now().difference(ultima).abs() < _intervalo) {
      return true;
    }
    _conferindo = true;
    try {
      await _buscar();
      return true;
    } catch (_) {
      return false;
    } finally {
      _conferindo = false;
    }
  }

  Future<String> _buscar() async {
    final aqui = (await canal.invokeMapMethod<String, Object?>('instalada'))!;
    instalada = aqui['versao']! as String;
    final texto = utf8.decode(await _baixar('$app.json', 64 * 1024));
    final achada = NovaVersao.ler(jsonDecode(texto));
    nova = achada.codigo > (aqui['codigo']! as int) ? achada : null;
    _conferida = DateTime.now();
    notifyListeners();
    return aqui['pasta']! as String;
  }

  Future<void> atualizar() async {
    if (progresso != null) return;
    progresso = 0;
    erro = null;
    baixada = false;
    notifyListeners();
    unawaited(_telaAcesa(true));
    try {
      // confere de novo: pode ter saído outra versão desde o aviso
      final pasta = Directory(await _buscar());
      final n = nova;
      if (n == null) return;
      final pronto = File('${pasta.path}/${n.codigo}.apk');
      await _obter(n, pasta, pronto);
      await canal.invokeMethod<void>('instalar', pronto.path);
      baixada = true;
    } on _ArquivoRuim {
      erro = 'O arquivo não chegou inteiro. Tente de novo.';
    } on PlatformException {
      erro = 'O celular não abriu a instalação. Tente de novo.';
    } on FileSystemException {
      erro = 'Não deu para guardar o arquivo. Veja se tem espaço no celular.';
    } catch (_) {
      erro = 'A internet falhou. Tente de novo: continua de onde parou.';
    } finally {
      progresso = null;
      notifyListeners();
      unawaited(_telaAcesa(false));
    }
  }

  /// Com a tela apagada o Android não deixa abrir a instalação.
  static Future<void> _telaAcesa(bool sim) async {
    try {
      await canal.invokeMethod<void>('telaAcesa', sim);
    } catch (_) {} // é só conforto: não atrapalha a atualização
  }

  void _andou(int bytes, int total) {
    final novo = bytes / total;
    if ((novo * 100).floor() == ((progresso ?? 0) * 100).floor()) return;
    progresso = novo;
    notifyListeners();
  }

  Future<void> _obter(NovaVersao n, Directory pasta, File pronto) async {
    final andamento = File('${pasta.path}/${n.sha256}.parte');
    await pasta.create(recursive: true);
    await for (final f in pasta.list()) {
      final nome = f.uri.pathSegments.last;
      if (nome != '${n.codigo}.apk' && nome != '${n.sha256}.parte') {
        await f.delete(recursive: true); // sobra de versão antiga
      }
    }
    if (await pronto.exists()) {
      if (await _confere(pronto, n)) return;
      await pronto.delete();
    }

    final saida = await andamento.open(mode: FileMode.append);
    try {
      final prontas = (await saida.length() ~/ n.parte).clamp(
        0,
        n.partes.length,
      );
      await saida.truncate(prontas * n.parte);
      await saida.setPosition(prontas * n.parte);
      for (var i = prontas; i < n.partes.length; i++) {
        _andou(i * n.parte, n.tamanho);
        final certo = i < n.partes.length - 1
            ? n.parte
            : n.tamanho - i * n.parte;
        final bytes = await _insistir(
          () => _baixar(
            n.partes[i],
            certo,
            chegou: (b) => _andou(i * n.parte + b, n.tamanho),
          ),
        );
        if (bytes.length != certo) throw const _ArquivoRuim();
        await saida.writeFrom(bytes);
      }
    } finally {
      await saida.close();
    }
    progresso = 1;
    notifyListeners();
    if (!await _confere(andamento, n)) {
      await andamento.delete();
      throw const _ArquivoRuim();
    }
    await andamento.rename(pronto.path);
  }

  static Future<bool> _confere(File f, NovaVersao n) async =>
      await f.length() == n.tamanho &&
      (await sha256.bind(f.openRead()).first).toString() == n.sha256;

  static Future<T> _insistir<T>(Future<T> Function() tarefa) async {
    for (var vez = 1; ; vez++) {
      try {
        return await tarefa();
      } on _ArquivoRuim {
        rethrow;
      } catch (_) {
        if (vez == 3) rethrow;
        await Future<void>.delayed(Duration(seconds: vez));
      }
    }
  }

  Future<Uint8List> _baixar(
    String nome,
    int limite, {
    void Function(int bytes)? chegou,
  }) async {
    final http = HttpClient()..connectionTimeout = const Duration(seconds: 15);
    try {
      final pedido = await http.getUrl(Uri.parse('$servidor/$nome'));
      final r = await pedido.close().timeout(const Duration(seconds: 25));
      if (r.statusCode != 200) throw HttpException('${r.statusCode}');
      final bytes = BytesBuilder(copy: false);
      await for (final b in r.timeout(const Duration(seconds: 25))) {
        bytes.add(b);
        if (bytes.length > limite) throw const _ArquivoRuim();
        chegou?.call(bytes.length);
      }
      return bytes.takeBytes();
    } finally {
      http.close(force: true);
    }
  }
}

class _ArquivoRuim implements Exception {
  const _ArquivoRuim();
}
