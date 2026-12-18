import 'package:flutter/material.dart';
import '../../theme/skeleton.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:printing/printing.dart';

import '../../core/formatadores.dart';
import '../../core/privacidade.dart';
import '../../core/providers.dart';
import '../../models/conta_pagar.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import '../../theme/vertex_colors.dart';
import '../estoque/estoque_provider.dart';
import '../financeiro/financeiro_provider.dart';
import '../financeiro/status_conta.dart';
import 'relatorio_dados.dart';
import 'relatorio_pdf.dart';
import 'relatorio_periodo.dart';
import 'relatorio_provider.dart';

class RelatoriosScreen extends ConsumerStatefulWidget {
  const RelatoriosScreen({super.key});

  @override
  ConsumerState<RelatoriosScreen> createState() => _RelatoriosScreenState();
}

class _RelatoriosScreenState extends ConsumerState<RelatoriosScreen> {
  bool _exportando = false;

  Future<void> _exportarPdf(RelatorioDados dados) async {
    setState(() => _exportando = true);
    try {
      final nomeLoja =
          ref.read(sessaoControllerProvider).nomeLoja ?? 'Vertex ERP';
      final bytes = await gerarPdfRelatorio(
        dados: dados,
        nomeLoja: nomeLoja,
        rotuloPeriodo: ref.read(relatorioPeriodoProvider).rotulo,
      );
      await Printing.sharePdf(
        bytes: bytes,
        filename: 'relatorio_vertex_erp.pdf',
      );
    } finally {
      if (mounted) setState(() => _exportando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final periodo = ref.watch(relatorioPeriodoProvider);
    final dados = ref.watch(relatorioProvider).valueOrNull;

    void escolher(PeriodoRel p) =>
        ref.read(relatorioPeriodoProvider.notifier).state = p;

    return DefaultTabController(
      length: 4,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Relatórios'),
          actions: [
            IconButton(
              tooltip: 'Exportar PDF',
              onPressed: dados == null || _exportando
                  ? null
                  : () => _exportarPdf(dados),
              icon: const Icon(Icons.picture_as_pdf_outlined),
            ),
            const BotaoOlhoValores(),
          ],
          bottom: const TabBar(
            tabs: [
              Tab(text: 'Caixa'),
              Tab(text: 'Boletos'),
              Tab(text: 'Geral'),
              Tab(text: 'Estoque'),
            ],
          ),
        ),
        body: Column(
          children: [
            _SeletorPeriodo(periodo: periodo, aoEscolher: escolher),
            Expanded(
              child: TabBarView(
                children: [
                  _AbaCaixa(periodo: periodo),
                  _AbaBoletos(periodo: periodo),
                  _AbaGeral(periodo: periodo),
                  const _AbaEstoque(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SeletorPeriodo extends StatelessWidget {
  const _SeletorPeriodo({required this.periodo, required this.aoEscolher});

  final PeriodoRel periodo;
  final ValueChanged<PeriodoRel> aoEscolher;

  @override
  Widget build(BuildContext context) {
    final ehMes = periodo.tipo == TipoPeriodo.mes;
    final mesAtual = periodo.mesesAtras == 0;

    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: Column(
        children: [
          SizedBox(
            height: 44,
            child: ListView(
              scrollDirection: Axis.horizontal,
              children: [
                for (final (t, r) in const [
                  (TipoPeriodo.hoje, 'Hoje'),
                  (TipoPeriodo.seteDias, '7 dias'),
                  (TipoPeriodo.quinzeDias, '15 dias'),
                  (TipoPeriodo.mes, 'Mês'),
                ]) ...[
                  ChipFiltro(
                    rotulo: r,
                    ligado: periodo.tipo == t,
                    aoTocar: () => aoEscolher(PeriodoRel(t)),
                  ),
                  const SizedBox(width: 8),
                ],
              ],
            ),
          ),
          const SizedBox(height: 8),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (ehMes)
                IconButton(
                  tooltip: 'Mês anterior',
                  icon: const Icon(Icons.chevron_left_outlined),
                  onPressed: () => aoEscolher(
                    PeriodoRel(
                      TipoPeriodo.mes,
                      mesesAtras: periodo.mesesAtras + 1,
                    ),
                  ),
                ),
              Text(
                periodo.rotulo,
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              if (ehMes)
                IconButton(
                  tooltip: 'Mês seguinte',
                  icon: const Icon(Icons.chevron_right_outlined),
                  onPressed: mesAtual
                      ? null
                      : () => aoEscolher(
                          PeriodoRel(
                            TipoPeriodo.mes,
                            mesesAtras: periodo.mesesAtras - 1,
                          ),
                        ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Quanto entrou de verdade: tudo menos o crediário (que ainda está no caderno).
double _entrou(RelatorioDados d) => d.mixPagamento.entries
    .where((e) => e.key.toUpperCase() != 'PRAZO')
    .fold(0.0, (s, e) => s + e.value);

class _CartaoGrande extends StatelessWidget {
  const _CartaoGrande(this.rotulo, this.numero, {this.cor, this.detalhe});

  final String rotulo;
  final double numero;
  final Color? cor;
  final String? detalhe;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: cor ?? VertexColors.primaria,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            rotulo,
            style: const TextStyle(color: Colors.white70, fontSize: 13),
          ),
          ValorContando(
            valor: numero,
            builder: (_, v) => Text(
              moedaTela(v),
              style: const TextStyle(
                color: Colors.white,
                fontSize: 32,
                fontWeight: FontWeight.w700,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
          ),
          if (detalhe != null)
            Text(
              detalhe!,
              style: const TextStyle(color: Colors.white70, fontSize: 13),
            ),
        ],
      ),
    );
  }
}

Widget _linha(String rotulo, String valor, {Color? cor, bool forte = false}) {
  return Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: Row(
      children: [
        Expanded(child: Text(rotulo)),
        Text(
          valor,
          style: TextStyle(
            fontWeight: forte ? FontWeight.w700 : FontWeight.w700,
            fontSize: forte ? 16 : null,
            color: cor,
            fontFeatures: const [FontFeature.tabularFigures()],
          ),
        ),
      ],
    ),
  );
}

Widget _erro(VoidCallback tentar) => Center(
  child: Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      const Text('Não foi possível carregar.'),
      TextButton(onPressed: tentar, child: const Text('Tentar de novo')),
    ],
  ),
);

class _AbaCaixa extends ConsumerWidget {
  const _AbaCaixa({required this.periodo});

  final PeriodoRel periodo;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(relatorioProvider);
    return async.when(
      loading: () => const SkeletonList(),
      error: (_, _) => _erro(() => ref.invalidate(relatorioProvider)),
      data: (d) {
        final total = d.mixPagamento.values.fold(0.0, (s, v) => s + v);
        return RefreshIndicator(
          onRefresh: () => ref.refresh(relatorioProvider.future),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            children: [
              _CartaoGrande(
                'Entrou',
                _entrou(d),
                detalhe: 'sem contar o que ficou no caderno',
              ),
              const SizedBox(height: 16),
              Card(
                margin: EdgeInsets.zero,
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    children: [
                      _linha(
                        'Vendido (com crediário)',
                        moedaTela(d.valorVendas),
                      ),
                      _linha('Número de vendas', '${d.totalVendas}'),
                      _linha('Ticket médio', moedaTela(d.ticketMedio)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              const Text(
                'Por forma de pagamento',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              Card(
                margin: EdgeInsets.zero,
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: d.mixPagamento.isEmpty
                      ? Text(
                          'Nenhuma venda nesse período.',
                          style: TextStyle(color: VertexColors.textoSecundario),
                        )
                      : Column(
                          children: [
                            for (final e in d.mixPagamento.entries)
                              Padding(
                                padding: const EdgeInsets.symmetric(
                                  vertical: 8,
                                ),
                                child: Column(
                                  children: [
                                    _linha(
                                      formatarFormaPagamento(e.key),
                                      moedaTela(e.value),
                                    ),
                                    BarraProgresso(
                                      fracao: total <= 0 ? 0 : e.value / total,
                                      cor: VertexColors.primaria,
                                    ),
                                  ],
                                ),
                              ),
                          ],
                        ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _AbaBoletos extends ConsumerWidget {
  const _AbaBoletos({required this.periodo});

  final PeriodoRel periodo;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(contasPagarProvider);
    return async.when(
      loading: () => const SkeletonList(),
      error: (_, _) => _erro(() => ref.invalidate(contasPagarProvider)),
      data: (todas) {
        final contas = todas
            .where((c) => periodo.contem(c.dataVencimento))
            .toList();
        double soma(bool Function(StatusVisualConta) f) => contas
            .where((c) => f(statusVisual(c)))
            .fold(0.0, (s, c) => s + c.valor);
        final pago = soma((s) => s == StatusVisualConta.paga);
        final vencido = soma((s) => s == StatusVisualConta.vencida);
        final aPagar = soma(
          (s) =>
              s == StatusVisualConta.aVencer ||
              s == StatusVisualConta.venceHoje,
        );

        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
          children: [
            Row(
              children: [
                Expanded(child: _MiniTotal('Pago', pago, VertexColors.sucesso)),
                const SizedBox(width: 8),
                Expanded(
                  child: _MiniTotal('A pagar', aPagar, VertexColors.primaria),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _MiniTotal('Vencidos', vencido, VertexColors.erro),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (contas.isEmpty)
              Padding(
                padding: const EdgeInsets.all(24),
                child: Text(
                  'Nenhum boleto vence nesse período.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: VertexColors.textoSecundario),
                ),
              )
            else
              Card(
                margin: EdgeInsets.zero,
                child: Column(
                  children: [for (final c in contas) _LinhaConta(conta: c)],
                ),
              ),
          ],
        );
      },
    );
  }
}

class _MiniTotal extends StatelessWidget {
  const _MiniTotal(this.rotulo, this.valor, this.cor);

  final String rotulo;
  final double valor;
  final Color cor;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              rotulo,
              style: TextStyle(
                fontSize: 12,
                color: VertexColors.textoSecundario,
              ),
            ),
            const SizedBox(height: 2),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                moedaTela(valor),
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: cor,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _LinhaConta extends StatelessWidget {
  const _LinhaConta({required this.conta});

  final ContaPagar conta;

  @override
  Widget build(BuildContext context) {
    final st = statusVisual(conta);
    final d = conta.dataVencimento;
    return ListTile(
      title: Text(
        conta.descricao ?? 'Boleto',
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      subtitle: Text(
        'vence ${d.day.toString().padLeft(2, '0')}/'
        '${d.month.toString().padLeft(2, '0')} · ${st.rotulo}',
        style: TextStyle(color: st.cor),
      ),
      trailing: Text(
        moedaTela(conta.valor),
        style: const TextStyle(fontWeight: FontWeight.w700),
      ),
    );
  }
}

class _AbaGeral extends ConsumerWidget {
  const _AbaGeral({required this.periodo});

  final PeriodoRel periodo;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dadosAsync = ref.watch(relatorioProvider);
    final contas = ref.watch(contasPagarProvider).valueOrNull ?? const [];

    return dadosAsync.when(
      loading: () => const SkeletonList(),
      error: (_, _) => _erro(() => ref.invalidate(relatorioProvider)),
      data: (d) {
        final entrou = _entrou(d);
        final saiu = contas
            .where(
              (c) =>
                  c.status == 'PAGO' &&
                  c.dataPagamento != null &&
                  periodo.contem(c.dataPagamento!),
            )
            .fold(0.0, (s, c) => s + c.valor);
        final resultado = entrou - saiu;

        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
          children: [
            _CartaoGrande(
              'Resultado',
              resultado,
              cor: resultado < 0 ? VertexColors.erro : VertexColors.primaria,
              detalhe: 'Entrou − Saiu',
            ),
            const SizedBox(height: 16),
            Card(
              margin: EdgeInsets.zero,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    _linha(
                      'Entrou',
                      moedaTela(entrou),
                      cor: VertexColors.sucesso,
                    ),
                    _linha(
                      'Saiu (boletos pagos)',
                      moedaTela(saiu),
                      cor: VertexColors.erro,
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            Card(
              margin: EdgeInsets.zero,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    _linha(
                      'Boletos pendentes (total)',
                      moedaTela(d.contasPagarPendente),
                    ),
                    _linha(
                      'Fiado a receber (total)',
                      moedaTela(d.contasReceberPendente),
                    ),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _AbaEstoque extends ConsumerWidget {
  const _AbaEstoque();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(produtosProvider);
    return async.when(
      loading: () => const SkeletonList(),
      error: (_, _) => _erro(() => ref.invalidate(produtosProvider)),
      data: (ps) {
        double valorDe(p) => p.precoVenda * (p.estoque > 0 ? p.estoque : 0);
        final total = ps.fold(0.0, (s, p) => s + valorDe(p));
        final maiores = [...ps]
          ..sort((a, b) => valorDe(b).compareTo(valorDe(a)));

        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
          children: [
            _CartaoGrande(
              'Valor em estoque',
              total,
              detalhe:
                  '${ps.length} produtos · ${ps.where((p) => p.estoqueBaixo).length} acabando · '
                  '${ps.where((p) => p.semEstoque).length} sem estoque',
            ),
            const SizedBox(height: 16),
            const Text(
              'Onde está o dinheiro parado',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            Card(
              margin: EdgeInsets.zero,
              child: Column(
                children: [
                  for (final p in maiores.take(8))
                    ListTile(
                      title: Text(
                        p.nome,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      subtitle: Text('${p.estoque} un.'),
                      trailing: Text(
                        moedaTela(valorDe(p)),
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}
