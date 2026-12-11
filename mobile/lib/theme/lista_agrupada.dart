import 'package:flutter/material.dart';

/// Varias linhas dentro de um unico card, separadas por divisoria fina
/// -- o jeito "tabela" do Desktop, em vez de um card solto por item.
class ListaAgrupada extends StatelessWidget {
  const ListaAgrupada({super.key, required this.linhas, this.recuo = 16});

  final List<Widget> linhas;

  /// Recuo a esquerda da divisoria (alinha com o texto, nao com a borda).
  final double recuo;

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          for (var i = 0; i < linhas.length; i++) ...[
            if (i > 0) Divider(indent: recuo),
            linhas[i],
          ],
        ],
      ),
    );
  }
}

/// Lista longa em cards agrupados, construida sob demanda: as linhas vao em
/// blocos de [porBloco] (cada bloco um [ListaAgrupada]) dentro de um
/// ListView.builder, entao so' os blocos perto da tela sao construidos. Um
/// `ListView(children: [ListaAgrupada(...)])` construia as centenas de
/// linhas de uma vez.
class ListaEmBlocos extends StatelessWidget {
  const ListaEmBlocos({
    super.key,
    required this.total,
    required this.construir,
    this.cabecalho,
    this.recuo = 16,
    this.porBloco = 25,
    this.padding = const EdgeInsets.fromLTRB(16, 0, 16, 24),
  });

  final int total;

  /// Constroi a linha [i] (so' chamado para os blocos visiveis).
  final Widget Function(int i) construir;
  final Widget? cabecalho;
  final double recuo;
  final int porBloco;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    final blocos = (total / porBloco).ceil();
    final extra = cabecalho == null ? 0 : 1;

    return ListView.builder(
      padding: padding,
      itemCount: blocos + extra,
      itemBuilder: (context, i) {
        if (extra == 1 && i == 0) return cabecalho!;
        final b = i - extra;
        final inicio = b * porBloco;
        final fim = (inicio + porBloco).clamp(0, total);
        return Padding(
          padding: EdgeInsets.only(top: b > 0 ? 8 : 0),
          child: ListaAgrupada(
            recuo: recuo,
            linhas: [for (var j = inicio; j < fim; j++) construir(j)],
          ),
        );
      },
    );
  }
}

/// Titulo de grupo acima de uma [ListaAgrupada]: rotulo a esquerda e,
/// opcionalmente, um resumo (total, contagem) a direita.
class CabecalhoGrupo extends StatelessWidget {
  const CabecalhoGrupo(this.titulo, {super.key, this.resumo});

  final String titulo;
  final String? resumo;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;

    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 18, 4, 8),
      child: Row(
        children: [
          Expanded(child: Text(titulo.toUpperCase(), style: tema.labelSmall)),
          if (resumo != null)
            Text(
              resumo!,
              style: tema.labelMedium?.copyWith(
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            ),
        ],
      ),
    );
  }
}
