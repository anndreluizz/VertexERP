import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../core/formatadores.dart';
import '../../core/providers.dart';
import '../../core/valor_digitado.dart';
import '../../models/caixa.dart';
import 'caixas_provider.dart';

/// Caixa aberto do usuario logado (null = fechado). GET /caixa/aberto
/// vale pra qualquer usuario, nao so' financeiro.
final caixaAbertoProvider = FutureProvider.autoDispose<Caixa?>((ref) async {
  final api = ref.watch(apiClientProvider);
  final lojaId = ref.watch(lojaFiltroProvider);
  final r = await api.dio.get(
    '/caixa/aberto',
    queryParameters: lojaId != null ? {'loja_id': lojaId} : null,
  );
  return r.data == null ? null : Caixa.fromJson(r.data as Map<String, dynamic>);
});

/// Resposta imediata: ao confirmar, a pilula ja mostra o novo estado (true =
/// aberto); volta a null quando o servidor responde.
final caixaOtimistaProvider = StateProvider<bool?>((ref) => null);

/// Abre (se fechado) ou fecha (se aberto) o caixa. Mostra o motivo do
/// servidor em caso de erro (ex.: sem permissao caixa.fechar).
Future<void> gerenciarCaixa(BuildContext context, WidgetRef ref) async {
  final caixa = await ref.read(caixaAbertoProvider.future);
  if (!context.mounted) return;

  final aberto = caixa != null;
  final usuario = ref.read(sessaoControllerProvider).usuario;
  final pode = aberto
      ? usuario?.podeFecharCaixa ?? true
      : usuario?.podeAbrirCaixa ?? true;
  if (!pode) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          'Você não tem permissão para ${aberto ? 'fechar' : 'abrir'} o '
          'caixa. Peça a um administrador.',
        ),
      ),
    );
    return;
  }
  final dados = await showDialog<Map<String, double>>(
    context: context,
    builder: (_) => _DialogoCaixa(caixa: caixa),
  );
  if (dados == null || !context.mounted) return;

  final messenger = ScaffoldMessenger.of(context);
  final lojaId = ref.read(lojaFiltroProvider);
  ref.read(caixaOtimistaProvider.notifier).state = !aberto;
  try {
    await ref
        .read(apiClientProvider)
        .dio
        .post(
          aberto ? '/caixa/fechar' : '/caixa/abrir',
          data: aberto
              ? {
                  'valor_contado': dados['contado'],
                  'valor_guardado': dados['guardado'],
                  'valor_retirado': dados['retirado'],
                }
              : {'saldo_inicial': dados['contado']},
          queryParameters: lojaId != null ? {'loja_id': lojaId} : null,
        );
    HapticFeedback.lightImpact();
    ref.invalidate(caixaAbertoProvider);
    await ref.read(caixaAbertoProvider.future);
    ref.read(caixaOtimistaProvider.notifier).state = null;
    ref.invalidate(caixasProvider);
    messenger.showSnackBar(
      SnackBar(content: Text(aberto ? 'Caixa fechado.' : 'Caixa aberto.')),
    );
  } catch (e) {
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          mensagemDeErro(e, fallback: 'Não foi possível concluir.'),
        ),
      ),
    );
  }
}

/// Abrir: troco inicial. Fechar: valor contado + pra onde vai o dinheiro
/// (cofre/banco, retirada dos socios; o resto fica de troco). Igual ao Desktop.
class _DialogoCaixa extends StatefulWidget {
  const _DialogoCaixa({this.caixa});

  final Caixa? caixa;

  @override
  State<_DialogoCaixa> createState() => _DialogoCaixaState();
}

class _DialogoCaixaState extends State<_DialogoCaixa> {
  final _contado = TextEditingController();
  final _guardado = TextEditingController();
  final _retirado = TextEditingController(text: '0,00');
  String? _erro;

  bool get _fechando => widget.caixa != null;

  @override
  void dispose() {
    _contado.dispose();
    _guardado.dispose();
    _retirado.dispose();
    super.dispose();
  }

  Widget _campo(
    TextEditingController c,
    String rotulo, {
    ValueChanged<String>? aoMudar,
  }) => TextField(
    controller: c,
    onChanged: aoMudar,
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: rotulo),
  );

  double get _troco =>
      (lerValor(_contado.text) ?? 0) -
      (lerValor(_guardado.text) ?? 0) -
      (lerValor(_retirado.text) ?? 0);

  void _confirmar() {
    final contado = lerValor(_contado.text);
    if (contado == null || contado < 0) {
      setState(() => _erro = 'Informe o valor.');
      return;
    }
    if (!_fechando) {
      Navigator.pop(context, {'contado': contado});
      return;
    }
    final guardado = lerValor(_guardado.text) ?? 0;
    final retirado = lerValor(_retirado.text) ?? 0;
    if (guardado < 0 || retirado < 0 || guardado + retirado > contado + 0.009) {
      setState(() => _erro = 'Cofre + retirada não pode passar do contado.');
      return;
    }
    Navigator.pop(context, {
      'contado': contado,
      'guardado': guardado,
      'retirado': retirado,
    });
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(_fechando ? 'Fechar caixa' : 'Abrir caixa'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (_fechando)
              Text(
                'Aberto com ${formatarMoeda(widget.caixa!.saldoInicial)}. '
                'Conte o dinheiro da gaveta.',
              ),
            _campo(
              _contado,
              _fechando ? 'Valor contado (R\$)' : 'Troco inicial (R\$)',
              aoMudar: (v) {
                if (_fechando) {
                  // como no Desktop: por padrao tudo vai pro cofre/banco
                  _guardado.text = v;
                }
                setState(() => _erro = null);
              },
            ),
            if (_fechando) ...[
              _campo(
                _guardado,
                'Vai para o cofre/banco (R\$)',
                aoMudar: (_) => setState(() => _erro = null),
              ),
              _campo(
                _retirado,
                'Retirada dos sócios (R\$)',
                aoMudar: (_) => setState(() => _erro = null),
              ),
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'Fica de troco: ${formatarMoeda(_troco < 0 ? 0 : _troco)}',
                ),
              ),
            ],
            if (_erro != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(_erro!, style: const TextStyle(color: Colors.red)),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: _confirmar,
          child: Text(_fechando ? 'Fechar' : 'Abrir'),
        ),
      ],
    );
  }
}
