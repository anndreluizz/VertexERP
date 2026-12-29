import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../models/assinatura.dart';

final assinaturaProvider = FutureProvider.autoDispose<Assinatura>((ref) async {
  final r = await ref.watch(apiClientProvider).dio.get('/licenca/');
  return Assinatura.fromJson(r.data as Map<String, dynamic>);
});

final precosProvider = FutureProvider.autoDispose<PrecosPlanos>((ref) async {
  final r = await ref.watch(apiClientProvider).dio.get('/licenca/planos');
  return PrecosPlanos.fromJson(r.data as Map<String, dynamic>);
});

/// O servidor da loja fala com o de assinaturas antes de responder, às vezes
/// duas vezes: precisa de mais prazo que o resto do app.
final _semPressa = Options(receiveTimeout: const Duration(seconds: 60));

class AssinaturaActions {
  AssinaturaActions(this._ref);

  final Ref _ref;

  Future<Assinatura> _mudar(String rota, [Map<String, dynamic>? dados]) async {
    final r = await _ref
        .read(apiClientProvider)
        .dio
        .post('/licenca/$rota', data: dados, options: _semPressa);
    return Assinatura.fromJson(r.data as Map<String, dynamic>);
  }

  Future<Assinatura> verificar() => _mudar('verificar');
  Future<Assinatura> cancelar() => _mudar('cancelar');
  Future<Assinatura> trocar(Plano p) => _mudar('trocar', {'plano': p.codigo});

  /// Endereço da fatura no Asaas, com Pix, boleto ou cartão.
  Future<Uri> assinar(
    Plano plano, {
    required String nome,
    required String documento,
    required String email,
  }) async {
    final r = await _ref
        .read(apiClientProvider)
        .dio
        .post(
          '/licenca/assinar',
          data: {
            'plano': plano.codigo,
            'nome': nome,
            'cpf_cnpj': documento,
            'email': email,
          },
          options: _semPressa,
        );
    final url = Uri.tryParse('${(r.data as Map)['url']}');
    if (url == null || url.scheme != 'https') {
      throw const FormatException('fatura sem endereço');
    }
    return url;
  }

  /// Só para o formulário já vir preenchido: se falhar, a pessoa digita.
  Future<({String nome, String documento})> dadosDaLoja() async {
    try {
      final r = await _ref.read(apiClientProvider).dio.get('/configuracoes/');
      final c = r.data as Map<String, dynamic>;
      return (
        nome: c['nome_loja'] as String? ?? '',
        documento: c['cnpj_cpf'] as String? ?? '',
      );
    } catch (_) {
      return (nome: '', documento: '');
    }
  }
}

final assinaturaActionsProvider = Provider((ref) => AssinaturaActions(ref));
