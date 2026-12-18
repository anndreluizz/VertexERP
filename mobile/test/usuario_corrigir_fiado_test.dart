import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/models/usuario.dart';

Usuario _u({bool admin = false, List<String> permissoes = const []}) =>
    Usuario.fromJson({
      'id': 1,
      'nome': 'x',
      'email': 'x@x',
      'ativo': true,
      'admin': admin,
      'permissoes': permissoes,
    });

void main() {
  test('podeCorrigirFiado: admin ou permissão fiado.corrigir', () {
    expect(_u(admin: true).podeCorrigirFiado, isTrue);
    expect(_u(permissoes: ['fiado.corrigir']).podeCorrigirFiado, isTrue);
    expect(_u().podeCorrigirFiado, isFalse);
  });
}
