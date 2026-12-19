import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/abas.dart';
import 'package:mobile/theme/barra_inferior.dart';

Widget _app({
  int selecionada = abaInicio,
  required ValueChanged<int> aoSelecionar,
  int naoLidas = 0,
  double fonte = 1.0,
}) => MaterialApp(
  home: MediaQuery(
    data: MediaQueryData(textScaler: TextScaler.linear(fonte)),
    child: Scaffold(
      bottomNavigationBar: BarraInferior(
        selecionada: selecionada,
        aoSelecionar: aoSelecionar,
        aoMenu: () {},
        naoLidas: naoLidas,
      ),
    ),
  ),
);

void main() {
  testWidgets('mostra os cinco rótulos', (tester) async {
    await tester.pumpWidget(_app(aoSelecionar: (_) {}));
    for (final r in ['Início', 'Clientes', 'Vender', 'Estoque', 'Menu']) {
      expect(find.text(r), findsOneWidget, reason: r);
    }
  });

  testWidgets('toque em Vender chama aoSelecionar(abaVender)', (tester) async {
    int? tocada;
    await tester.pumpWidget(_app(aoSelecionar: (i) => tocada = i));
    await tester.tap(find.text('Vender'));
    expect(tocada, abaVender);
    expect(abaVender, 2);
  });

  testWidgets('toque em Estoque chama aoSelecionar(abaEstoque)', (
    tester,
  ) async {
    int? tocada;
    await tester.pumpWidget(_app(aoSelecionar: (i) => tocada = i));
    await tester.tap(find.text('Estoque'));
    expect(tocada, abaEstoque);
    expect(abaEstoque, 3);
  });

  testWidgets('selo do Menu: 3, 99+ e escondido em zero', (tester) async {
    await tester.pumpWidget(_app(aoSelecionar: (_) {}, naoLidas: 3));
    expect(find.text('3'), findsOneWidget);

    await tester.pumpWidget(_app(aoSelecionar: (_) {}, naoLidas: 120));
    expect(find.text('99+'), findsOneWidget);

    await tester.pumpWidget(_app(aoSelecionar: (_) {}, naoLidas: 0));
    expect(find.text('0'), findsNothing);
    expect(
      tester
          .widgetList<Badge>(find.byType(Badge))
          .where((b) => b.isLabelVisible),
      isEmpty,
    );
  });

  testWidgets('fonte grande não estoura a barra', (tester) async {
    await tester.pumpWidget(_app(aoSelecionar: (_) {}, fonte: 1.3));
    expect(tester.takeException(), isNull);
  });
}
