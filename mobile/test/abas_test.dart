import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/abas.dart';

void main() {
  test('índices são distintos e contíguos', () {
    expect(
      [abaInicio, abaClientes, abaVender, abaEstoque],
      [0, 1, 2, 3],
    );
  });

  test('índice antigo é limitado à barra nova', () {
    expect(abaValida(7), 3);
    expect(abaValida(-1), 0);
    expect(abaValida(3), 3);
  });
}
