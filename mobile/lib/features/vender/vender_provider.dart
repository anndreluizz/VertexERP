import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../core/providers.dart';
import '../../models/produto.dart';
import '../clientes/clientes_provider.dart';
import '../dashboard/dashboard_provider.dart';
import '../estoque/estoque_provider.dart';
import '../vendas/vendas_provider.dart';
import 'venda_logica.dart';

/// Carrinho da venda em andamento.
class CarrinhoController extends StateNotifier<List<ItemCarrinho>> {
  CarrinhoController() : super(const []);

  /// Soma 1 do produto (respeita o estoque). Devolve a mensagem de erro
  /// ou null se deu certo.
  String? adicionar(Produto p) {
    final i = state.indexWhere((x) => x.produtoId == p.id);
    final qtdAtual = i < 0 ? 0 : state[i].qtd;
    if (p.estoque <= qtdAtual) {
      return p.estoque <= 0
          ? '${p.nome} está sem estoque.'
          : 'Só tem ${p.estoque} de ${p.nome} em estoque.';
    }
    if (i < 0) {
      state = [
        ...state,
        ItemCarrinho(
          produtoId: p.id,
          nome: p.nome,
          preco: (p.precoEfetivo * 100).round(),
          qtd: 1,
          estoque: p.estoque,
        ),
      ];
    } else {
      state = [
        for (var k = 0; k < state.length; k++)
          k == i ? state[k].comQtd(qtdAtual + 1) : state[k],
      ];
    }
    return null;
  }

  /// +1 / -1 (sem passar do estoque).
  void mudar(int produtoId, int delta) {
    state = [
      for (final i in state)
        if (i.produtoId != produtoId)
          i
        else if (i.qtd + delta <= 0)
          i
        else if (i.estoque != null && i.qtd + delta > i.estoque!)
          i
        else
          i.comQtd(i.qtd + delta),
    ];
  }

  void remover(int produtoId) =>
      state = state.where((i) => i.produtoId != produtoId).toList();

  void limpar() => state = const [];
}

final carrinhoProvider =
    StateNotifierProvider<CarrinhoController, List<ItemCarrinho>>(
      (ref) => CarrinhoController(),
    );

/// Desconto da venda em centavos. Zera quando o carrinho muda.
final descontoProvider = StateProvider<int>((ref) {
  ref.watch(carrinhoProvider);
  return 0;
});

/// Pagamentos da venda. Voltam a vazio quando o carrinho ou o desconto muda, para
/// não sobrar pagamento de um total antigo.
final pagamentosProvider = StateProvider<List<Pagamento>>((ref) {
  ref.watch(carrinhoProvider);
  ref.watch(descontoProvider);
  return const [];
});

String _novaChave() =>
    '${DateTime.now().microsecondsSinceEpoch}-${Random().nextInt(1 << 31)}';

/// Uma chave por venda: se o toque em "Concluir" for repetido (rede ruim),
/// o servidor devolve a mesma venda em vez de criar outra. Muda quando o
/// carrinho ou os pagamentos mudam, para nunca reaproveitar a venda antiga.
final chaveVendaProvider = StateProvider<String>((ref) {
  ref.watch(carrinhoProvider);
  ref.watch(descontoProvider);
  ref.watch(pagamentosProvider);
  return _novaChave();
});

class VendaConcluida {
  const VendaConcluida({
    required this.vendaId,
    required this.total,
    required this.pagamentos,
    required this.troco,
    this.desconto = 0,
    this.clienteId,
    this.clienteNome,
    this.novoSaldo,
  });

  final int vendaId;
  final int total; // centavos
  final List<Pagamento> pagamentos;
  final int troco; // centavos
  final int desconto; // centavos
  final int? clienteId;
  final String? clienteNome;
  final double? novoSaldo;
}

class VenderActions {
  VenderActions(this._ref);

  final Ref _ref;

  /// Envia a venda. Devolve [VendaConcluida] ou lança [ErroVenda] com a
  /// mensagem do servidor em português ("Não existe caixa aberto…").
  Future<VendaConcluida> concluir({
    String Function(int id)? nomeCliente,
  }) async {
    final itens = _ref.read(carrinhoProvider);
    final desconto = _ref.read(descontoProvider);
    final pagamentos = _ref.read(pagamentosProvider);
    final corpo = montarVenda(
      itens: itens,
      pagamentos: pagamentos,
      chave: _ref.read(chaveVendaProvider),
      desconto: desconto,
    );

    final api = _ref.read(apiClientProvider);
    final lojaId = _ref.read(lojaFiltroProvider);
    final int vendaId;
    try {
      final r = await api.dio.post(
        '/vendas/',
        data: corpo,
        queryParameters: lojaId != null ? {'loja_id': lojaId} : null,
      );
      vendaId = (r.data as Map<String, dynamic>)['id'] as int;
    } catch (e) {
      throw ErroVenda(
        mensagemDeErro(e, fallback: 'Não foi possível concluir a venda.'),
      );
    }

    final clienteId = corpo['cliente_id'] as int?;
    double? novoSaldo;
    if (clienteId != null) {
      try {
        final r = await api.dio.get('/fiado/saldo/$clienteId');
        novoSaldo = (r.data['saldo'] as num).toDouble();
      } catch (_) {
        // a venda saiu; so' nao mostramos o saldo novo
      }
    }

    final resultado = VendaConcluida(
      vendaId: vendaId,
      total: totalCarrinho(itens) - desconto,
      desconto: desconto,
      pagamentos: pagamentos,
      troco: pagamentos.fold(0, (s, p) => s + (p.troco ?? 0)),
      clienteId: clienteId,
      clienteNome: clienteId == null ? null : nomeCliente?.call(clienteId),
      novoSaldo: novoSaldo,
    );

    // venda feita: carrinho novo, chave nova, telas se atualizam
    _ref.read(carrinhoProvider.notifier).limpar();
    _ref.invalidate(vendasProvider);
    _ref.invalidate(produtosProvider);
    _ref.invalidate(clientesProvider);
    _ref.invalidate(dashboardProvider);
    _ref.invalidate(movimentosFiadoProvider);
    if (clienteId != null) {
      _ref.invalidate(saldoFiadoProvider(clienteId));
      _ref.invalidate(historicoFiadoProvider(clienteId));
    }
    return resultado;
  }
}

final venderActionsProvider = Provider((ref) => VenderActions(ref));
