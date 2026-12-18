import 'package:flutter/material.dart';

import 'animacoes.dart';

/// Revela o conteudo quando ele aparece (depois do carregamento): fade +
/// subida curta. Respeita "reduzir movimento".
class Revelar extends StatelessWidget {
  const Revelar({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (movimentoReduzido(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 350),
      curve: Curves.easeOutCubic,
      builder: (context, t, filho) => Opacity(
        opacity: t,
        child: Transform.translate(
          offset: Offset(0, 12 * (1 - t)),
          child: filho,
        ),
      ),
      child: child,
    );
  }
}
