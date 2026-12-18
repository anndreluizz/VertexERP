import 'package:flutter/material.dart';

import 'animacoes.dart';

/// Busca que abre: fechada e' so' a lupa; ao tocar, estica ate' a largura
/// toda e abre o teclado. Fechar (X) limpa o texto e o filtro.
class BuscaExpansivel extends StatefulWidget {
  const BuscaExpansivel({
    super.key,
    required this.dica,
    required this.aoMudar,
    this.textoInicial = '',
  });

  final String dica;
  final ValueChanged<String> aoMudar;
  final String textoInicial;

  @override
  State<BuscaExpansivel> createState() => _BuscaExpansivelState();
}

class _BuscaExpansivelState extends State<BuscaExpansivel> {
  late final _texto = TextEditingController(text: widget.textoInicial);
  final _foco = FocusNode();
  late bool _aberta = widget.textoInicial.isNotEmpty;

  @override
  void dispose() {
    _texto.dispose();
    _foco.dispose();
    super.dispose();
  }

  void _alternar() {
    setState(() => _aberta = !_aberta);
    if (_aberta) {
      _foco.requestFocus();
    } else {
      _texto.clear();
      _foco.unfocus();
      widget.aoMudar('');
    }
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, c) => Align(
        alignment: Alignment.centerRight,
        child: AnimatedContainer(
          duration: movimentoReduzido(context)
              ? Duration.zero
              : const Duration(milliseconds: 240),
          curve: Curves.easeOutCubic,
          width: _aberta ? c.maxWidth : 48,
          height: 48,
          child: _aberta
              ? TextField(
                  controller: _texto,
                  focusNode: _foco,
                  onChanged: widget.aoMudar,
                  textInputAction: TextInputAction.search,
                  decoration: InputDecoration(
                    hintText: widget.dica,
                    prefixIcon: const Icon(Icons.search_outlined, size: 20),
                    suffixIcon: IconButton(
                      tooltip: 'Fechar busca',
                      icon: const Icon(Icons.close_outlined),
                      onPressed: _alternar,
                    ),
                  ),
                )
              : IconButton(
                  tooltip: 'Buscar',
                  icon: const Icon(Icons.search_outlined),
                  onPressed: _alternar,
                ),
        ),
      ),
    );
  }
}
