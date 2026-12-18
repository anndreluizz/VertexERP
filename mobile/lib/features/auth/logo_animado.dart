import 'package:flutter/material.dart';

import '../../theme/animacoes.dart';
import '../../theme/vertex_colors.dart';

/// Marca do app ("V" no quadrado azul) que "pula" na entrada: escala de
/// 0 a 1 com um leve estouro. Com "reduzir movimento" aparece pronta.
class LogoAnimado extends StatelessWidget {
  const LogoAnimado({super.key, this.tamanho = 78, this.invertido = false});

  final double tamanho;

  /// Branco com o "V" azul, pra usar sobre fundo azul.
  final bool invertido;

  @override
  Widget build(BuildContext context) {
    final reduzido = movimentoReduzido(context);

    return TweenAnimationBuilder<double>(
      tween: Tween(begin: reduzido ? 1 : 0, end: 1),
      duration: reduzido ? Duration.zero : const Duration(milliseconds: 700),
      curve: Curves.easeOutBack,
      builder: (context, escala, filho) => Transform.scale(
        key: const ValueKey('logo-escala'),
        scale: escala,
        child: filho,
      ),
      child: Container(
        width: tamanho,
        height: tamanho,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: invertido ? Colors.white : VertexColors.primaria,
          borderRadius: BorderRadius.circular(tamanho * 0.3),
          boxShadow: [
            BoxShadow(
              color: VertexColors.primaria.withValues(alpha: 0.3),
              blurRadius: 24,
              offset: const Offset(0, 8),
            ),
          ],
        ),
        child: Text(
          'V',
          style: TextStyle(
            color: invertido ? VertexColors.primaria : Colors.white,
            fontSize: tamanho * 0.56,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}
