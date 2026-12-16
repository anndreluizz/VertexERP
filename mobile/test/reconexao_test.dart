import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/api_client.dart';

/// Falha com timeout nas primeiras [falhas] chamadas e depois responde 200.
class _AdaptadorInstavel implements HttpClientAdapter {
  _AdaptadorInstavel(this.falhas);

  int falhas;
  int chamadas = 0;

  @override
  Future<ResponseBody> fetch(RequestOptions options,
      Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    chamadas++;
    if (chamadas <= falhas) {
      throw DioException(
          requestOptions: options, type: DioExceptionType.connectionTimeout);
    }
    return ResponseBody.fromString('ok', 200);
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  test('GET repete ate 2 vezes quando a rede falha', () async {
    final adaptador = _AdaptadorInstavel(2);
    final dio = ApiClient().dio..httpClientAdapter = adaptador;

    final resposta = await dio.get('http://servidor/teste');

    expect(resposta.statusCode, 200);
    expect(adaptador.chamadas, 3);
  });

  test('POST nunca repete (evita venda duplicada)', () async {
    final adaptador = _AdaptadorInstavel(5);
    final dio = ApiClient().dio..httpClientAdapter = adaptador;

    await expectLater(
        dio.post('http://servidor/teste'), throwsA(isA<DioException>()));
    expect(adaptador.chamadas, 1);
  });
}
