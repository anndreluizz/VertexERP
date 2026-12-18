import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/mensagem_lembrete.dart';

void main() {
  test('preenche {nome}, {saldo} e {loja}', () {
    final t = MensagemLembrete.preencher(
      'Oi {nome}, você deve {saldo}. {loja}',
      nome: 'Maria',
      saldo: 46.7,
      loja: 'Andre Pesca',
    );
    expect(t, contains('Maria'));
    expect(t, contains('46,70'));
    expect(t, contains('Andre Pesca'));
    expect(t, isNot(contains('{')));
  });
}
