import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/formatadores.dart';
import '../../core/privacidade.dart';
import '../../models/venda.dart';
import '../../theme/vertex_colors.dart';
import '../../core/providers.dart';
import 'venda_acoes.dart';
import 'vendas_provider.dart';

class VendaDetalheScreen extends ConsumerWidget {
  const VendaDetalheScreen({super.key, required this.venda});

  final Venda venda;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final produtosAsync = ref.watch(produtosLookupProvider);
    final usuario = ref.watch(sessaoControllerProvider).usuario;
    final finalizada = venda.status == 'FINALIZADA';
    // venda sem itens é compra fiada anotada na ficha: não tem o que devolver
    final podeDevolver =
        finalizada &&
        venda.itens.isNotEmpty &&
        (usuario?.podeDevolver ?? false);
    final podeCancelar = finalizada && (usuario?.podeCancelarVenda ?? false);

    return Scaffold(
      appBar: AppBar(title: Text('Venda #${venda.id}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    moedaTela(venda.valorTotal),
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    formatarQuando(venda.data),
                    style: TextStyle(color: VertexColors.textoSecundario),
                  ),
                  if (venda.status == 'CANCELADA')
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text(
                        'Venda cancelada',
                        style: TextStyle(
                          color: VertexColors.erro,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  const Divider(height: 28),
                  if (venda.usuarioNome != null)
                    _linha(context, 'Vendedor', venda.usuarioNome!),
                  _linha(
                    context,
                    'Forma de pagamento',
                    formatarFormaPagamento(venda.formaPagamento),
                  ),
                  if (venda.formaPagamento2 != null)
                    _linha(
                      context,
                      'Segunda forma',
                      '${formatarFormaPagamento(venda.formaPagamento2)} '
                          '(${moedaTela(venda.valorForma2 ?? 0)})',
                    ),
                  if (venda.desconto > 0)
                    _linha(
                      context,
                      'Desconto',
                      '- ${moedaTela(venda.desconto)}',
                    ),
                  if (venda.observacao != null && venda.observacao!.isNotEmpty)
                    _linha(context, 'Observação', venda.observacao!),
                  if (venda.lucro != null)
                    _linha(context, 'Lucro estimado', moedaTela(venda.lucro!)),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          Text('Itens', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          Card(
            child: produtosAsync.when(
              loading: () => const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              ),
              error: (erro, _) => Column(
                children: venda.itens
                    .map((item) => _linhaItem(context, item, null))
                    .toList(),
              ),
              data: (nomes) => Column(
                children: venda.itens
                    .map((item) => _linhaItem(context, item, nomes))
                    .toList(),
              ),
            ),
          ),
          if (podeDevolver) ...[
            const SizedBox(height: 24),
            OutlinedButton.icon(
              onPressed: () => devolverItens(
                context,
                ref,
                venda,
                produtosAsync.valueOrNull ?? const {},
              ),
              icon: const Icon(Icons.assignment_return_outlined),
              label: const Text('Devolver itens'),
            ),
          ],
          if (podeCancelar) ...[
            SizedBox(height: podeDevolver ? 8 : 24),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                foregroundColor: VertexColors.erro,
              ),
              onPressed: () => cancelarVenda(context, ref, venda),
              icon: const Icon(Icons.cancel_outlined),
              label: const Text('Cancelar venda'),
            ),
          ],
        ],
      ),
    );
  }

  Widget _linha(BuildContext context, String rotulo, String valor) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(rotulo, style: TextStyle(color: VertexColors.textoSecundario)),
          Flexible(
            child: Text(
              valor,
              textAlign: TextAlign.right,
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }

  Widget _linhaItem(
    BuildContext context,
    ItemVenda item,
    Map<int, String>? nomes,
  ) {
    final nome = nomes?[item.produtoId] ?? 'Produto #${item.produtoId}';

    return Padding(
      padding: const EdgeInsets.all(16),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(nome, style: const TextStyle(fontWeight: FontWeight.w700)),
                Text(
                  '${item.quantidade}x ${moedaTela(item.valorUnitario)}',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: VertexColors.textoSecundario,
                  ),
                ),
              ],
            ),
          ),
          Text(
            moedaTela(item.subtotal),
            style: const TextStyle(fontWeight: FontWeight.w700),
          ),
        ],
      ),
    );
  }
}
