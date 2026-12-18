import 'package:flutter/material.dart';

/// Uma luz so': vem de cima, entao toda sombra cai pra baixo, suave e
/// sem borda dura. Duas camadas (curta + longa) dao o efeito de elevacao.
class VertexSombra {
  VertexSombra._();

  static List<BoxShadow> get suave => [
    for (final (dy, blur) in const [
      (1.0, 2.0),
      (2.0, 4.0),
      (4.0, 8.0),
      (8.0, 16.0),
    ])
      BoxShadow(
        color: Colors.black.withValues(alpha: 0.04),
        blurRadius: blur,
        offset: Offset(0, dy),
      ),
  ];
}
