import 'package:flutter/material.dart';

import '../../core/formatadores.dart';
import '../../core/valor_digitado.dart';
import '../../theme/vertex_colors.dart';
import 'venda_logica.dart';

/// Desconto da venda, em reais ou em porcentagem. Devolve os centavos
/// (0 = tirar o desconto) ou null se a pessoa fechou sem mudar.
class DescontoSheet extends StatefulWidget {
  const DescontoSheet({
    super.key,
    required this.subtotal,
    required this.atual,
    required this.semLimite,
  });

  final int subtotal;
  final int atual;
  final bool semLimite;

  @override
  State<DescontoSheet> createState() => _DescontoSheetState();
}

class _DescontoSheetState extends State<DescontoSheet> {
  late final _campo = TextEditingController(
    text: widget.atual > 0
        ? (widget.atual / 100).toStringAsFixed(2).replaceAll('.', ',')
        : '',
  );
  bool _porcento = false;
  String? _erro;

  @override
  void dispose() {
    _campo.dispose();
    super.dispose();
  }

  int? get _centavos {
    final v = lerValor(_campo.text);
    if (v == null) return null;
    return _porcento
        ? descontoPorPercentual(widget.subtotal, v)
        : (v * 100).round();
  }

  void _aplicar() {
    final desconto = _centavos;
    if (desconto == null || desconto <= 0) {
      setState(() => _erro = 'Informe um desconto maior que zero.');
      return;
    }
    try {
      validarDesconto(widget.subtotal, desconto, semLimite: widget.semLimite);
      Navigator.of(context).pop(desconto);
    } on ErroVenda catch (e) {
      setState(() => _erro = e.mensagem);
    }
  }

  @override
  Widget build(BuildContext context) {
    final desconto = _centavos ?? 0;
    final mostraPrevia = desconto > 0 && desconto < widget.subtotal;
    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        16,
        0,
        16,
        24 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            'Desconto na venda',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            children: [
              for (final porcento in [false, true])
                ChoiceChip(
                  label: Text(porcento ? 'Em %' : 'Em R\$'),
                  selected: _porcento == porcento,
                  onSelected: (_) => setState(() {
                    if (_porcento != porcento) _campo.clear();
                    _porcento = porcento;
                    _erro = null;
                  }),
                ),
            ],
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _campo,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: soNumeros,
            onChanged: (_) => setState(() => _erro = null),
            onSubmitted: (_) => _aplicar(),
            decoration: InputDecoration(
              labelText: _porcento ? 'Desconto (%)' : 'Desconto (R\$)',
              errorText: _erro,
              errorMaxLines: 3,
              helperText: widget.semLimite
                  ? null
                  : 'Você pode dar até 10%: '
                        '${formatarMoeda(descontoLivre(widget.subtotal) / 100)}',
            ),
          ),
          if (mostraPrevia)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                'De ${formatarMoeda(widget.subtotal / 100)} por '
                '${formatarMoeda((widget.subtotal - desconto) / 100)}',
                style: TextStyle(
                  color: VertexColors.sucesso,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          const SizedBox(height: 16),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
            onPressed: _aplicar,
            child: const Text('Aplicar desconto'),
          ),
          if (widget.atual > 0)
            TextButton(
              style: TextButton.styleFrom(minimumSize: const Size(0, 48)),
              onPressed: () => Navigator.of(context).pop(0),
              child: const Text('Tirar desconto'),
            ),
        ],
      ),
    );
  }
}
