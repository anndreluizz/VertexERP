import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/formatadores.dart';
import '../../core/privacidade.dart';
import '../../core/texto.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import '../../theme/lista_agrupada.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import '../../core/providers.dart';
import '../../models/conta_pagar.dart';
import '../clientes/cliente_detalhe_screen.dart';
import '../financeiro/financeiro_provider.dart';
import 'venda_detalhe_screen.dart';
import 'vendas_provider.dart';

/// Movimento: tudo que aconteceu na loja, do mais novo ao mais antigo,
/// separado por dia. Verde entrou, azul ficou no caderno, vermelho saiu.
class _Mov {
  _Mov(this.data, this.titulo, this.detalhe, this.valor, this.tipo, this.abrir);

  final DateTime data;
  final String titulo;
  final String detalhe;
  final double valor;
  final int tipo; // 0 entrou · 1 caderno · 2 saiu · 3 cancelada
  final void Function(BuildContext) abrir;
}

final _movimentosProvider = FutureProvider.autoDispose<List<_Mov>>((ref) async {
  final atividade = await ref.watch(atividadeVendasProvider.future);
  final contas =
      (ref.watch(sessaoControllerProvider).usuario?.financeiro ?? true)
      ? (ref.watch(contasPagarProvider).valueOrNull ?? const [])
      : const <ContaPagar>[];
  final lista = <_Mov>[];

  for (final a in atividade) {
    switch (a) {
      case AtividadeVenda(:final venda):
        final cancelada = venda.status.toUpperCase().contains('CANCEL');
        final noCaderno =
            venda.formaPagamento == 'PRAZO' && venda.formaPagamento2 == null;
        final parteCaderno = (!cancelada && venda.formaPagamento2 == 'PRAZO')
            ? (venda.valorForma2 ?? 0)
            : 0.0;
        final formas = [
          formatarFormaPagamento(venda.formaPagamento),
          if (venda.formaPagamento2 != null)
            formatarFormaPagamento(venda.formaPagamento2),
        ].join(' + ');
        lista.add(
          _Mov(
            venda.data,
            'Venda #${venda.id}',
            cancelada
                ? 'cancelada'
                : (parteCaderno > 0
                      ? '$formas · ${formatarMoeda(parteCaderno)} no caderno'
                      : formas),
            venda.valorTotal - parteCaderno,
            cancelada ? 3 : (noCaderno ? 1 : 0),
            (c) => Navigator.of(c).push(
              MaterialPageRoute(
                builder: (_) => VendaDetalheScreen(venda: venda),
              ),
            ),
          ),
        );
      case AtividadeRecebimento(:final movimento, :final clienteNome):
        lista.add(
          _Mov(
            movimento.data,
            nomePessoa(clienteNome),
            'recebeu do caderno',
            movimento.valor,
            0,
            (c) => Navigator.of(c).push(
              MaterialPageRoute(
                builder: (_) =>
                    ClienteDetalheScreen(clienteId: movimento.clienteId),
              ),
            ),
          ),
        );
    }
  }

  for (final c in contas) {
    if (c.status == 'PAGO' && c.dataPagamento != null) {
      lista.add(
        _Mov(
          c.dataPagamento!,
          c.descricao ?? 'Boleto',
          'conta paga',
          c.valor,
          2,
          (_) {},
        ),
      );
    }
  }

  lista.sort((a, b) => b.data.compareTo(a.data));
  return lista.take(60).toList();
});

class MovimentoScreen extends ConsumerWidget {
  const MovimentoScreen({super.key});

  static String _dia(DateTime d) {
    final hoje = DateTime.now();
    final h = DateTime(hoje.year, hoje.month, hoje.day);
    final x = DateTime(d.year, d.month, d.day);
    if (x == h) return 'Hoje';
    if (x == h.subtract(const Duration(days: 1))) return 'Ontem';
    return '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(_movimentosProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Movimento'),
        actions: const [BotaoOlhoValores()],
      ),
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(atividadeVendasProvider);
          ref.invalidate(contasPagarProvider);
          await ref.read(_movimentosProvider.future);
        },
        child: async.when(
          loading: () => const SkeletonList(),
          error: (_, _) => ListView(
            children: const [
              SizedBox(height: 80),
              Center(
                child: Text(
                  'Não foi possível carregar o movimento. Puxe a tela para baixo para tentar de novo.',
                ),
              ),
            ],
          ),
          data: (itens) {
            if (itens.isEmpty) {
              return ListView(
                children: const [
                  SizedBox(height: 80),
                  Center(
                    child: Text(
                      'Nada movimentado ainda.\nVendas, fiado e recebimentos aparecem aqui.',
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              );
            }
            String? ultimo;
            final filhos = <Widget>[];
            for (final m in itens) {
              final dia = _dia(m.data);
              if (dia != ultimo) {
                filhos.add(CabecalhoGrupo(dia));
                ultimo = dia;
              }
              final k = filhos.length;
              filhos.add(
                EntradaSuave(
                  atraso: Duration(milliseconds: 30 * (k < 8 ? k : 8)),
                  child: _LinhaMov(m: m),
                ),
              );
            }
            return ListView(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
              children: filhos,
            );
          },
        ),
      ),
    );
  }
}

class _LinhaMov extends StatelessWidget {
  const _LinhaMov({required this.m});

  final _Mov m;

  @override
  Widget build(BuildContext context) {
    final (cor, sinal) = switch (m.tipo) {
      0 => (VertexColors.sucesso, '+ '),
      1 => (VertexColors.primaria, ''),
      2 => (VertexColors.erro, '− '),
      _ => (VertexColors.textoTerciario, ''),
    };
    final hora =
        '${m.data.hour.toString().padLeft(2, '0')}:${m.data.minute.toString().padLeft(2, '0')}';

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => m.abrir(context),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              AvatarIniciais(
                nome: m.titulo,
                fundo: cor.withValues(alpha: 0.12),
                cor: cor,
                tamanho: 40,
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      m.titulo,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    Text(
                      m.detalhe,
                      style: TextStyle(
                        fontSize: 12.5,
                        color: VertexColors.textoSecundario,
                      ),
                    ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    '$sinal${moedaTela(m.valor)}',
                    style: TextStyle(
                      fontWeight: FontWeight.w700,
                      color: cor,
                      decoration: m.tipo == 3
                          ? TextDecoration.lineThrough
                          : null,
                    ),
                  ),
                  Text(
                    hora,
                    style: TextStyle(
                      fontSize: 12,
                      color: VertexColors.textoSecundario,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
