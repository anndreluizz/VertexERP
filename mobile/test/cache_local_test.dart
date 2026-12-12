import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:mobile/core/cache_local.dart';

void main() {
  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });

  test('limpar apaga tudo que foi guardado no cache', () async {
    await CacheLocal.salvar('dashboard:1', '{"total": 10}');
    await CacheLocal.salvar('dashboard:2', '{"total": 20}');

    expect(await CacheLocal.ler('dashboard:1'), isNotNull);

    await CacheLocal.limpar();

    expect(await CacheLocal.ler('dashboard:1'), isNull);
    expect(await CacheLocal.ler('dashboard:2'), isNull);
  });

  test('limpar com o cache ja vazio nao falha', () async {
    await CacheLocal.limpar();
    await CacheLocal.limpar();
  });
}
