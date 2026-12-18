import 'dart:typed_data';

import 'package:dio/dio.dart' show Options, ResponseType;
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../models/produto.dart';

final produtosProvider = FutureProvider.autoDispose<List<Produto>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final lojaId = ref.watch(lojaFiltroProvider);
  // o servidor entrega no maximo 500 por pagina: busca todas, senao
  // produto cadastrado depois do 500o some da lista e da busca
  const pagina = 500;
  final todos = <dynamic>[];
  while (true) {
    final resposta = await api.dio.get(
      '/produtos/',
      queryParameters: {
        'limit': pagina,
        'skip': todos.length,
        'loja_id': ?lojaId,
      },
    );
    final lote = resposta.data as List<dynamic>;
    todos.addAll(lote);
    if (lote.length < pagina) break;
  }

  final produtos = todos
      .map((json) => Produto.fromJson(json as Map<String, dynamic>))
      .where((produto) => produto.ativo)
      .toList();

  // criticos primeiro: sem estoque, depois estoque baixo, depois o
  // resto em ordem alfabetica
  produtos.sort((a, b) {
    int prioridade(Produto p) {
      if (p.semEstoque) return 0;
      if (p.estoqueBaixo) return 1;
      return 2;
    }

    final diferenca = prioridade(a) - prioridade(b);
    return diferenca != 0 ? diferenca : a.nome.compareTo(b.nome);
  });

  return produtos;
});

/// Foto do produto (só chame quando `temFoto`). Baixa com o login do app.
final fotoProdutoProvider = FutureProvider.autoDispose.family<Uint8List?, int>((
  ref,
  id,
) async {
  try {
    final r = await ref
        .read(apiClientProvider)
        .dio
        .get<List<int>>(
          '/produtos/$id/foto',
          options: Options(responseType: ResponseType.bytes),
        );
    return Uint8List.fromList(r.data ?? const []);
  } catch (_) {
    return null;
  }
});
