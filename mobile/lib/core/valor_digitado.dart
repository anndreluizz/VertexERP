import 'package:flutter/services.dart';

/// Lê um valor em reais digitado pelo usuário. Com vírgula, o ponto é
/// milhar ("1.500,50"); sem vírgula, o ponto é decimal ("10.50", teclado
/// em inglês). Devolve null se não for número.
double? lerValor(String texto) {
  final t = texto.trim();
  if (t.isEmpty) return null;
  return double.tryParse(
    t.contains(',') ? t.replaceAll('.', '').replaceAll(',', '.') : t,
  );
}

/// Campo de valor: so' digitos, ponto e virgula.
final soNumeros = <TextInputFormatter>[
  FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
];
