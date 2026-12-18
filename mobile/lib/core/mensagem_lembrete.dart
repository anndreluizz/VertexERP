import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'formatadores.dart';

/// Texto do lembrete de cobrança que o dono escreve uma vez. {nome}, {saldo}
/// e {loja} são preenchidos sozinhos. Fica guardado neste aparelho.
class MensagemLembrete {
  static const padrao =
      'Olá, {nome}! 👋\n\n'
      'Passando pra lembrar que você tem um saldo em aberto no valor '
      'de {saldo}.\n\n'
      'Qualquer dúvida, é só chamar. Obrigado!\n{loja}';

  static const _chave = 'mensagem_lembrete';
  static const _storage = FlutterSecureStorage();

  static Future<String> ler() async {
    try {
      final v = await _storage.read(key: _chave);
      return (v == null || v.trim().isEmpty) ? padrao : v;
    } catch (_) {
      return padrao;
    }
  }

  static Future<void> salvar(String texto) =>
      _storage.write(key: _chave, value: texto.trim().isEmpty ? padrao : texto);

  static String preencher(
    String modelo, {
    required String nome,
    required double saldo,
    required String loja,
  }) => modelo
      .replaceAll('{nome}', nome)
      .replaceAll('{saldo}', formatarMoeda(saldo))
      .replaceAll('{loja}', loja);
}
