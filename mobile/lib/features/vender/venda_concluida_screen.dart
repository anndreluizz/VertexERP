import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/abas.dart';
import '../../core/formatadores.dart';
import '../../core/providers.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import '../../theme/vertex_colors.dart';
import '../clientes/cliente_detalhe_screen.dart';
import 'vender_provider.dart';

/// Passo 3: confirmação, como foi pago, troco e novo saldo do cliente.
class VendaConcluidaScreen extends ConsumerWidget {
  const VendaConcluidaScreen({super.key, required this.venda});

  final VendaConcluida venda;

  void _voltarParaAba(BuildContext context, WidgetRef ref, int aba) {
    ref.read(abaSelecionadaProvider.notifier).state = aba;
    Navigator.of(context).popUntil((r) => r.isFirst);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return PopScope(
      // depois de vender, "voltar" nao reabre o pagamento
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _voltarParaAba(context, ref, abaVender);
      },
      child: Scaffold(
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 40, 24, 24),
            children: [
              Center(
                child: ValorContando(
                  valor: 1,
                  duracao: const Duration(milliseconds: 600),
                  builder: (_, v) => Transform.scale(
                    scale: 0.4 + 0.6 * v,
                    child: Opacity(
                      opacity: v,
                      child: Container(
                        width: 76,
                        height: 76,
                        decoration: BoxDecoration(
                          color: VertexColors.sucesso,
                          shape: BoxShape.circle,
                        ),
                        child: const Icon(
                          Icons.check_outlined,
                          size: 46,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              const Center(
                child: Text(
                  'Venda concluída',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
                ),
              ),
              Center(
                child: Text(
                  formatarMoeda(venda.total / 100),
                  style: TextStyle(
                    fontSize: 34,
                    fontWeight: FontWeight.w700,
                    fontFeatures: tabular,
                    color: VertexColors.primaria,
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    children: [
                      if (venda.desconto > 0)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Desconto dado'),
                              Text(
                                '- ${formatarMoeda(venda.desconto / 100)}',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                        ),
                      for (final p in venda.pagamentos)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                p.forma.rotulo +
                                    (p.clienteId != null &&
                                            (venda.clienteNome ?? '').isNotEmpty
                                        ? ' · ${venda.clienteNome}'
                                        : ''),
                              ),
                              Text(
                                formatarMoeda(p.valor / 100),
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              if (venda.troco > 0)
                _Destaque(
                  rotulo: 'Troco para o cliente',
                  valor: formatarMoeda(venda.troco / 100),
                  fundo: VertexColors.sucessoClaro,
                  cor: VertexColors.sucesso,
                ),
              if (venda.clienteId != null && venda.novoSaldo != null)
                _Destaque(
                  rotulo:
                      '${venda.clienteNome ?? 'Cliente'}\nnovo saldo no caderno',
                  valor: formatarMoeda(venda.novoSaldo!),
                  fundo: VertexColors.alertaClaro,
                  cor: VertexColors.alertaTexto,
                ),
              const SizedBox(height: 24),
              FilledButton(
                style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
                onPressed: () => _voltarParaAba(context, ref, abaVender),
                child: const Text('Nova venda'),
              ),
              if (venda.clienteId != null) ...[
                const SizedBox(height: 8),
                OutlinedButton(
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, 52),
                  ),
                  onPressed: () => Navigator.of(context).pushReplacement(
                    MaterialPageRoute(
                      builder: (_) =>
                          ClienteDetalheScreen(clienteId: venda.clienteId!),
                    ),
                  ),
                  child: const Text('Ver ficha do cliente'),
                ),
              ],
              const SizedBox(height: 8),
              OutlinedButton(
                style: OutlinedButton.styleFrom(minimumSize: const Size(0, 52)),
                onPressed: () => _voltarParaAba(context, ref, abaInicio),
                child: const Text('Voltar ao início'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Destaque extends StatelessWidget {
  const _Destaque({
    required this.rotulo,
    required this.valor,
    required this.fundo,
    required this.cor,
  });

  final String rotulo;
  final String valor;
  final Color fundo;
  final Color cor;

  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(top: 8),
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: fundo,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Flexible(
          child: Text(
            rotulo,
            style: TextStyle(color: cor, fontWeight: FontWeight.w700),
          ),
        ),
        Text(
          valor,
          style: TextStyle(
            color: cor,
            fontSize: 22,
            fontWeight: FontWeight.w700,
            fontFeatures: tabular,
          ),
        ),
      ],
    ),
  );
}
