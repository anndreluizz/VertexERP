import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/auth/logo_animado.dart';
import 'package:mobile/theme/animacoes.dart';

Widget _app(Widget filho, {bool reduzir = false}) => MaterialApp(
  home: MediaQuery(
    data: MediaQueryData(disableAnimations: reduzir),
    child: Scaffold(body: Center(child: filho)),
  ),
);

double _escala(WidgetTester t) => t
    .widget<Transform>(find.byKey(const ValueKey('logo-escala')))
    .transform
    .storage[0]; // escala no eixo X (o Z da matriz fica sempre em 1)

void main() {
  testWidgets('logo começa pequeno e chega a escala 1', (tester) async {
    await tester.pumpWidget(_app(const LogoAnimado()));
    expect(_escala(tester), lessThan(1.0));

    await tester.pump(const Duration(milliseconds: 800));
    expect(_escala(tester), closeTo(1.0, 0.001));
  });

  testWidgets('movimento reduzido: logo já aparece inteiro', (tester) async {
    await tester.pumpWidget(_app(const LogoAnimado(), reduzir: true));
    expect(_escala(tester), closeTo(1.0, 0.001));
  });

  testWidgets('EntradaSuave sem movimento: filho opaco no primeiro quadro', (
    tester,
  ) async {
    await tester.pumpWidget(
      _app(
        const EntradaSuave(
          atraso: Duration(milliseconds: 300),
          child: Text('oi'),
        ),
        reduzir: true,
      ),
    );
    expect(find.text('oi'), findsOneWidget);
    expect(
      find.ancestor(
        of: find.text('oi'),
        matching: find.byWidgetPredicate((w) => w is Opacity && w.opacity < 1),
      ),
      findsNothing,
    );
  });

  testWidgets('PainelQueSobe começa abaixo da tela e termina no lugar', (
    tester,
  ) async {
    await tester.pumpWidget(_app(const PainelQueSobe(child: Text('painel'))));
    FractionalTranslation t() => tester.widget<FractionalTranslation>(
      find.byKey(const ValueKey('painel-sobe')),
    );
    expect(t().translation.dy, closeTo(1.0, 0.001));

    await tester.pump(const Duration(milliseconds: 1300));
    expect(t().translation.dy, closeTo(0.0, 0.001));
  });

  testWidgets('PainelQueSobe com movimento reduzido já está no lugar', (
    tester,
  ) async {
    await tester.pumpWidget(
      _app(const PainelQueSobe(child: Text('painel')), reduzir: true),
    );
    expect(find.byKey(const ValueKey('painel-sobe')), findsNothing);
    expect(find.text('painel'), findsOneWidget);
  });

  testWidgets('ValorContando conta de 0 até o valor', (tester) async {
    Widget montar(bool reduzir) => _app(
      ValorContando(valor: 1240, builder: (_, v) => Text(v.toStringAsFixed(0))),
      reduzir: reduzir,
    );

    await tester.pumpWidget(montar(false));
    expect(find.text('0'), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1400));
    expect(find.text('1240'), findsOneWidget);

    await tester.pumpWidget(montar(true));
    expect(find.text('1240'), findsOneWidget);
  });
}
