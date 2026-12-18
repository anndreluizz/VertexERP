import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/formatadores.dart';
import 'package:mobile/core/privacidade.dart';
import 'package:mobile/theme/animacoes.dart';
import 'package:mobile/theme/componentes.dart';

void main() {
  testWidgets('olho funciona no cartão com valor contando', (tester) async {
    valoresOcultos.value = true;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: GestureDetector(
            onTap: () {},
            child: Column(
              children: [
                const BotaoOlhoValores(compacto: true),
                FittedBox(
                  child: ValorContando(
                    valor: 100,
                    builder: (c, v) => Text(moedaTela(v)),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 2));
    expect(find.text(mascaraValor), findsOneWidget);
    await tester.tap(find.byType(BotaoOlhoValores));
    await tester.pump();
    await tester.pump(const Duration(seconds: 2));
    expect(find.text(formatarMoeda(100)), findsOneWidget);
  });
}
