import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/texto.dart';

void main() {
  test('nome de pessoa em formato normal, ligações em minúscula', () {
    expect(nomePessoa('ANDRE LUIS COELHO LOPES'), 'Andre Luis Coelho Lopes');
    expect(nomePessoa('MARIA DA SILVA'), 'Maria da Silva');
    expect(nomePessoa('ADILENE (BELE)'), 'Adilene (Bele)');
    expect(nomePessoa('ANA'), 'Ana');
  });

  test('produto mantém sigla curta e medida, respeita o que já tem minúscula', () {
    expect(nomeProduto('AURA EDP FEM 75ML'), 'Aura EDP FEM 75ML');
    expect(nomeProduto('AGUA DE COLONIA'), 'Agua de Colonia');
    expect(nomeProduto('Camiseta Polo'), 'Camiseta Polo');
    expect(nomeProduto('300KM'), '300KM');
    expect(nomeProduto(''), '');
  });
}
