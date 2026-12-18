import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/valor_digitado.dart';

void main() {
  test('vírgula é decimal e ponto é milhar', () {
    expect(lerValor('1.500,50'), 1500.5);
    expect(lerValor('10,5'), 10.5);
  });
  test('ponto sozinho é decimal (teclado em inglês)', () {
    expect(lerValor('10.50'), 10.5);
    expect(lerValor('7'), 7);
  });
  test('vazio e lixo viram null', () {
    expect(lerValor(''), isNull);
    expect(lerValor('abc'), isNull);
  });
}
