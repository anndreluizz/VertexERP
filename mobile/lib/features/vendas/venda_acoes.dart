import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../core/formatadores.dart';
import '../../core/providers.dart';
import '../../core/valor_digitado.dart';
import '../../models/venda.dart';
import '../../theme/vertex_colors.dart';
import '../caixas/caixa_acoes.dart';
import '../clientes/clientes_provider.dart';
import '../dashboard/dashboard_provider.dart';
import '../estoque/estoque_provider.dart';
import 'vendas_provider.dart';

/// Quanto ainda pode voltar de cada item (id do item -> quantidade),
/// descontando o que já foi devolvido (GET /vendas/{id}/devolucoes).
Map<int, num> restantesParaDevolver(Venda venda, List<dynamic> devolucoes) {
  final voltou = <int, num>{};
  for (final d in devolucoes) {
    for (final i in d['itens'] as List<dynamic>) {
      final id = i['item_venda_id'] as int;
      voltou[id] = (voltou[id] ?? 0) + (i['quantidade'] as num);
    }
  }
  return {
    for (final i in venda.itens)
      i.id: _arredondar(i.quantidade - (voltou[i.id] ?? 0)),
  };
}

// 0,347 - 0,2 sobra 0,14699999...: o servidor trabalha com 3 casas
num _arredondar(num v) {
  final r = (v * 1000).round() / 1000;
  return r == r.roundToDouble() ? r.toInt() : r;
}

/// Valor que volta, com o desconto da venda rateado (como o servidor faz).
double valorDevolucao(Venda venda, Map<int, num> quantidades) {
  final soma = venda.itens.fold<double>(0, (s, i) => s + i.subtotal);
  if (soma <= 0) return 0;
  final fator = venda.valorTotal / soma;
  return venda.itens.fold<double>(0, (s, i) {
    final v = i.valorUnitario * (quantidades[i.id] ?? 0) * fator;
    return s + (v * 100).round() / 100;
  });
}

bool vendaFiada(Venda v) =>
    v.clienteId != null &&
    (v.formaPagamento == 'PRAZO' || v.formaPagamento2 == 'PRAZO');

void _atualizarTelas(WidgetRef ref, Venda venda) {
  ref.invalidate(vendasProvider);
  ref.invalidate(atividadeVendasProvider);
  ref.invalidate(dashboardProvider);
  ref.invalidate(produtosProvider);
  ref.invalidate(caixaAbertoProvider);
  ref.invalidate(movimentosFiadoProvider);
  final cliente = venda.clienteId;
  if (cliente != null) {
    ref.invalidate(saldoFiadoProvider(cliente));
    ref.invalidate(historicoFiadoProvider(cliente));
  }
}

/// Cancela a venda inteira (DELETE /vendas/{id}, exige vendas.cancelar).
Future<void> cancelarVenda(
  BuildContext context,
  WidgetRef ref,
  Venda venda,
) async {
  final feito = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _CancelarDialog(venda: venda),
  );
  if (feito == true && context.mounted) {
    _concluir(context, ref, venda, 'Venda cancelada.');
  }
}

/// Devolve parte dos itens (POST /vendas/{id}/devolucoes, exige
/// vendas.devolver).
Future<void> devolverItens(
  BuildContext context,
  WidgetRef ref,
  Venda venda,
  Map<int, String> nomes,
) async {
  final valor = await showModalBottomSheet<double>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => DevolverSheet(venda: venda, nomes: nomes),
  );
  if (valor != null && context.mounted) {
    _concluir(
      context,
      ref,
      venda,
      'Devolução de ${formatarMoeda(valor)} registrada.',
    );
  }
}

/// A tela da venda mostra os dados de antes: volta pra lista atualizada.
void _concluir(BuildContext context, WidgetRef ref, Venda venda, String texto) {
  final mensageiro = ScaffoldMessenger.of(context);
  _atualizarTelas(ref, venda);
  Navigator.of(context).pop();
  mensageiro.showSnackBar(SnackBar(content: Text(texto)));
}

class _CancelarDialog extends ConsumerStatefulWidget {
  const _CancelarDialog({required this.venda});

  final Venda venda;

  @override
  ConsumerState<_CancelarDialog> createState() => _CancelarDialogState();
}

class _CancelarDialogState extends ConsumerState<_CancelarDialog> {
  final _motivo = TextEditingController();
  bool _enviando = false;
  String? _erro;

  @override
  void dispose() {
    _motivo.dispose();
    super.dispose();
  }

  Future<void> _enviar() async {
    setState(() {
      _enviando = true;
      _erro = null;
    });
    final motivo = _motivo.text.trim();
    try {
      await ref
          .read(apiClientProvider)
          .dio
          .delete(
            '/vendas/${widget.venda.id}',
            queryParameters: motivo.isEmpty ? null : {'motivo': motivo},
          );
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _enviando = false;
        _erro = mensagemDeErro(
          e,
          fallback: 'Não foi possível cancelar a venda.',
        );
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text('Cancelar a venda #${widget.venda.id}?'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Os produtos voltam para o estoque e o pagamento de '
              '${formatarMoeda(widget.venda.valorTotal)} é estornado. '
              'Não dá para desfazer.',
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _motivo,
              enabled: !_enviando,
              maxLength: 255,
              decoration: const InputDecoration(
                labelText: 'Motivo (opcional)',
                counterText: '',
              ),
            ),
            if (_erro != null) _TextoErro(_erro!),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _enviando ? null : () => Navigator.of(context).pop(),
          child: const Text('Voltar'),
        ),
        FilledButton(
          style: FilledButton.styleFrom(backgroundColor: VertexColors.erro),
          onPressed: _enviando ? null : _enviar,
          child: Text(_enviando ? 'Cancelando…' : 'Cancelar venda'),
        ),
      ],
    );
  }
}

class DevolverSheet extends ConsumerStatefulWidget {
  const DevolverSheet({super.key, required this.venda, required this.nomes});

  final Venda venda;
  final Map<int, String> nomes;

  @override
  ConsumerState<DevolverSheet> createState() => _DevolverSheetState();
}

class _DevolverSheetState extends ConsumerState<DevolverSheet> {
  late final _campos = {
    for (final i in widget.venda.itens) i.id: TextEditingController(),
  };
  final _motivo = TextEditingController();
  late String _forma = vendaFiada(widget.venda) ? 'PRAZO' : 'DINHEIRO';
  Map<int, num>? _restantes;
  bool _enviando = false;
  String? _erro;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  @override
  void dispose() {
    for (final c in _campos.values) {
      c.dispose();
    }
    _motivo.dispose();
    super.dispose();
  }

  Future<void> _carregar() async {
    setState(() => _erro = null);
    try {
      final r = await ref
          .read(apiClientProvider)
          .dio
          .get('/vendas/${widget.venda.id}/devolucoes');
      if (!mounted) return;
      setState(
        () => _restantes = restantesParaDevolver(
          widget.venda,
          r.data as List<dynamic>,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(
        () => _erro = mensagemDeErro(
          e,
          fallback: 'Não foi possível carregar a venda.',
        ),
      );
    }
  }

  Map<int, num> get _quantidades => {
    for (final e in _campos.entries)
      if ((lerValor(e.value.text) ?? 0) > 0) e.key: lerValor(e.value.text)!,
  };

  String? _problema(Map<int, num> qtds) {
    for (final c in _campos.values) {
      if (c.text.trim().isNotEmpty && lerValor(c.text) == null) {
        return 'Confira as quantidades digitadas.';
      }
    }
    if (qtds.isEmpty) return 'Informe quanto volta de pelo menos um item.';
    for (final e in qtds.entries) {
      final resta = _restantes![e.key] ?? 0;
      if (e.value > resta) {
        return 'Só ${_numero(resta)} de um dos itens ainda pode voltar.';
      }
    }
    return null;
  }

  Future<void> _enviar() async {
    final qtds = _quantidades;
    final problema = _problema(qtds);
    if (problema != null) {
      setState(() => _erro = problema);
      return;
    }
    setState(() {
      _enviando = true;
      _erro = null;
    });
    try {
      final motivo = _motivo.text.trim();
      final r = await ref
          .read(apiClientProvider)
          .dio
          .post(
            '/vendas/${widget.venda.id}/devolucoes',
            data: {
              'itens': [
                for (final e in qtds.entries)
                  {'item_venda_id': e.key, 'quantidade': e.value},
              ],
              'forma_reembolso': _forma,
              'motivo': motivo.isEmpty ? null : motivo,
            },
          );
      if (!mounted) return;
      Navigator.of(context).pop((r.data['valor_total'] as num).toDouble());
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _enviando = false;
        _erro = mensagemDeErro(
          e,
          fallback: 'Não foi possível registrar a devolução.',
        );
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final restantes = _restantes;
    final fiada = vendaFiada(widget.venda);

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          16,
          0,
          16,
          16 + MediaQuery.of(context).viewInsets.bottom,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'Devolver itens da venda #${widget.venda.id}',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            if (restantes == null && _erro == null)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (restantes == null) ...[
              _TextoErro(_erro!),
              const SizedBox(height: 16),
              OutlinedButton(
                onPressed: _carregar,
                child: const Text('Tentar de novo'),
              ),
            ] else ...[
              for (final item in widget.venda.itens)
                _linha(item, restantes[item.id] ?? 0),
              const SizedBox(height: 16),
              DropdownButtonFormField<String>(
                initialValue: _forma,
                decoration: const InputDecoration(
                  labelText: 'Devolver o valor por',
                ),
                items: [
                  for (final f in const [
                    'DINHEIRO',
                    'PIX',
                    'DEBITO',
                    'CREDITO',
                  ])
                    DropdownMenuItem(
                      value: f,
                      child: Text(formatarFormaPagamento(f)),
                    ),
                  if (widget.venda.clienteId != null)
                    const DropdownMenuItem(
                      value: 'PRAZO',
                      child: Text('Abater do fiado do cliente'),
                    ),
                ],
                onChanged: _enviando
                    ? null
                    : (v) => setState(() => _forma = v ?? _forma),
              ),
              if (fiada && _forma != 'PRAZO')
                const _TextoErro(
                  'Esta venda foi no fiado: assim a dívida do cliente não '
                  'diminui.',
                ),
              const SizedBox(height: 16),
              TextField(
                controller: _motivo,
                enabled: !_enviando,
                maxLength: 255,
                decoration: const InputDecoration(
                  labelText: 'Motivo (opcional)',
                  counterText: '',
                ),
              ),
              const SizedBox(height: 16),
              Text(
                'Valor a devolver: '
                '${formatarMoeda(valorDevolucao(widget.venda, _quantidades))}',
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
              if (_erro != null) _TextoErro(_erro!),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _enviando ? null : _enviar,
                child: Text(_enviando ? 'Registrando…' : 'Registrar devolução'),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _linha(ItemVenda item, num resta) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.nomes[item.produtoId] ?? 'Produto #${item.produtoId}',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                Text(
                  resta > 0 ? 'Pode voltar: ${_numero(resta)}' : 'Já devolvido',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: VertexColors.textoSecundario,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 16),
          SizedBox(
            width: 96,
            child: TextField(
              controller: _campos[item.id],
              enabled: resta > 0 && !_enviando,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              inputFormatters: soNumeros,
              textAlign: TextAlign.center,
              decoration: const InputDecoration(labelText: 'Volta'),
              onChanged: (_) => setState(() => _erro = null),
            ),
          ),
        ],
      ),
    );
  }
}

String _numero(num v) => v.toString().replaceAll('.', ',');

class _TextoErro extends StatelessWidget {
  const _TextoErro(this.texto);

  final String texto;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: Text(texto, style: TextStyle(color: VertexColors.erro)),
  );
}
