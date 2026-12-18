import 'package:flutter/material.dart';

/// "Reduzir movimento" do sistema: animacoes novas nao rodam.
bool movimentoReduzido(BuildContext context) =>
    MediaQuery.of(context).disableAnimations;

/// Entrada suave (opacidade + leve deslize de baixo pra cima) --
/// usada pra dar uma sensacao "viva" quando uma lista de cards aparece
/// pela primeira vez, sem precisar de nenhum pacote de animacao.
/// [atraso] escalona cards em sequencia (ver EntradaEscalonada).
class EntradaSuave extends StatelessWidget {
  const EntradaSuave({
    super.key,
    required this.child,
    this.atraso = Duration.zero,
    this.duracao = const Duration(milliseconds: 320),
  });

  final Widget child;
  final Duration atraso;
  final Duration duracao;

  @override
  Widget build(BuildContext context) {
    if (movimentoReduzido(context)) return child;

    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: duracao + atraso,
      curve: Curves.easeOutCubic,
      builder: (context, valor, child) {
        // o atraso vira uma fatia "parada" no comeco da curva, sem
        // precisar de um AnimationController/Timer separado.
        final fracaoAtraso =
            atraso.inMilliseconds / (duracao + atraso).inMilliseconds;
        final progresso = fracaoAtraso >= 1
            ? 0.0
            : ((valor - fracaoAtraso) / (1 - fracaoAtraso)).clamp(0.0, 1.0);

        return Opacity(
          opacity: progresso,
          child: Transform.translate(
            offset: Offset(0, (1 - progresso) * 12),
            child: child,
          ),
        );
      },
      child: child,
    );
  }
}

/// Aplica EntradaSuave num conjunto de widgets, escalonando o atraso
/// de cada um (index * [intervalo]) -- o efeito "cascata" comum em
/// grades/listas de cards.
List<Widget> entradaEscalonada(
  List<Widget> filhos, {
  Duration intervalo = const Duration(milliseconds: 40),
}) {
  return [
    for (var i = 0; i < filhos.length; i++)
      EntradaSuave(atraso: intervalo * i, child: filhos[i]),
  ];
}

/// Painel que sobe de baixo da tela (ex.: o painel do login). Com
/// "reduzir movimento" ja aparece no lugar.
class PainelQueSobe extends StatelessWidget {
  const PainelQueSobe({
    super.key,
    required this.child,
    this.atraso = const Duration(milliseconds: 500),
    this.duracao = const Duration(milliseconds: 700),
  });

  final Widget child;
  final Duration atraso;
  final Duration duracao;

  @override
  Widget build(BuildContext context) {
    if (movimentoReduzido(context)) return child;

    final total = atraso + duracao;

    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: total,
      curve: Interval(
        atraso.inMilliseconds / total.inMilliseconds,
        1,
        curve: Curves.easeOutCubic,
      ),
      builder: (context, v, filho) => FractionalTranslation(
        key: const ValueKey('painel-sobe'),
        translation: Offset(0, 1 - v),
        child: filho,
      ),
      child: child,
    );
  }
}

/// Numero que "conta" de 0 ate [valor] (e, quando o valor muda, do valor
/// antigo ate o novo). Com "reduzir movimento" mostra o valor direto.
class ValorContando extends StatelessWidget {
  const ValorContando({
    super.key,
    required this.valor,
    required this.builder,
    this.duracao = const Duration(milliseconds: 1300),
  });

  final double valor;
  final Widget Function(BuildContext context, double valorAtual) builder;
  final Duration duracao;

  @override
  Widget build(BuildContext context) {
    if (movimentoReduzido(context)) return builder(context, valor);

    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: valor),
      duration: duracao,
      curve: Curves.easeOutCubic,
      builder: (context, v, _) => builder(context, v),
    );
  }
}
