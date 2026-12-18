import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'animacoes.dart';

/// Esmagar e esticar: ao tocar o filho achata (mais largo, mais baixo);
/// ao soltar volta com elastico, esticando um pouco antes de assentar.
/// Usa Listener, entao nao atrapalha o toque do InkWell/botao dentro.
class EsmagarEsticar extends StatefulWidget {
  const EsmagarEsticar({super.key, required this.child});

  final Widget child;

  @override
  State<EsmagarEsticar> createState() => _EsmagarEsticarState();
}

class _EsmagarEsticarState extends State<EsmagarEsticar> {
  bool _apertado = false;

  void _mudar(bool v) {
    if (_apertado != v) setState(() => _apertado = v);
  }

  @override
  Widget build(BuildContext context) {
    if (movimentoReduzido(context)) return widget.child;

    return Listener(
      onPointerDown: (_) {
        HapticFeedback.selectionClick(); // confirma o toque na hora
        _mudar(true);
      },
      onPointerUp: (_) => _mudar(false),
      onPointerCancel: (_) => _mudar(false),
      child: TweenAnimationBuilder<Offset>(
        tween: Tween(
          end: _apertado ? const Offset(1.12, 0.84) : const Offset(1, 1),
        ),
        duration: Duration(milliseconds: _apertado ? 110 : 520),
        curve: _apertado ? Curves.easeOut : Curves.elasticOut,
        builder: (context, s, filho) => Transform(
          alignment: Alignment.bottomCenter,
          transform: Matrix4.diagonal3Values(s.dx, s.dy, 1),
          child: filho,
        ),
        child: widget.child,
      ),
    );
  }
}
