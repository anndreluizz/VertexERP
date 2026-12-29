import 'package:flutter/material.dart';
import '../../theme/busca_expansivel.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/formatadores.dart';
import '../../models/produto.dart';
import '../../theme/lista_agrupada.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import '../../core/privacidade.dart';
import '../../core/providers.dart';
import '../../core/texto.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import 'cadastro_produto_screen.dart';
import 'estoque_provider.dart';
import 'somar_estoque.dart';

enum FiltroEstoque { todos, criticos, semEstoque }

// criticos = "Acabando" (estoque baixo, ainda não zerou)

final filtroEstoqueProvider = StateProvider<FiltroEstoque>(
  (ref) => FiltroEstoque.todos,
);

final buscaEstoqueProvider = StateProvider.autoDispose<String>((ref) => '');

class EstoqueScreen extends ConsumerWidget {
  const EstoqueScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final filtro = ref.watch(filtroEstoqueProvider);
    final produtosAsync = ref.watch(produtosProvider);
    final busca = ref.watch(buscaEstoqueProvider).trim().toLowerCase();
    final todos = produtosAsync.valueOrNull ?? const <Produto>[];
    final financeiro =
        ref.watch(sessaoControllerProvider).usuario?.financeiro ?? true;
    final podeSomar =
        ref.watch(sessaoControllerProvider).usuario?.podeAjustarEstoque ??
        false;

    return Scaffold(
      appBar: AppBar(title: const Text('Estoque')),
      floatingActionButton:
          ref.watch(sessaoControllerProvider).usuario?.podeCadastrarProduto ??
              true
          ? FloatingActionButton(
              tooltip: 'Novo produto',
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => const CadastroProdutoScreen(),
                ),
              ),
              child: const Icon(Icons.add_outlined),
            )
          : null,
      body: Column(
        children: [
          if (financeiro && todos.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
              child: _CartaoValorEstoque(produtos: todos),
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
            child: BuscaExpansivel(
              textoInicial: ref.watch(buscaEstoqueProvider),
              dica: 'Buscar por nome ou código',
              aoMudar: (texto) =>
                  ref.read(buscaEstoqueProvider.notifier).state = texto,
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 44,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              children: [
                for (final (f, rotulo, qtd) in [
                  (FiltroEstoque.todos, 'Todos', todos.length),
                  (
                    FiltroEstoque.criticos,
                    'Acabando',
                    todos.where((p) => p.estoqueBaixo).length,
                  ),
                  (
                    FiltroEstoque.semEstoque,
                    'Sem estoque',
                    todos.where((p) => p.semEstoque).length,
                  ),
                ]) ...[
                  ChipFiltro(
                    rotulo: '$rotulo · $qtd',
                    ligado: filtro == f,
                    aoTocar: () =>
                        ref.read(filtroEstoqueProvider.notifier).state = f,
                  ),
                  const SizedBox(width: 8),
                ],
              ],
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: () => ref.refresh(produtosProvider.future),
              child: produtosAsync.when(
                loading: () => const SkeletonList(),
                error: (erro, _) => ListView(
                  children: const [
                    SizedBox(height: 80),
                    Center(
                      child: Text(
                        'Não foi possível carregar os produtos. Puxe a tela para baixo para tentar de novo.',
                      ),
                    ),
                  ],
                ),
                data: (produtos) {
                  // buscando, procura em todos (o produto pode nao estar
                  // no filtro)
                  final filtrados =
                      (busca.isNotEmpty
                              ? produtos.where(
                                  (p) =>
                                      p.nome.toLowerCase().contains(busca) ||
                                      p.codigo.toLowerCase().contains(busca),
                                )
                              : switch (filtro) {
                                  FiltroEstoque.todos => produtos,
                                  FiltroEstoque.criticos => produtos.where(
                                    (p) => p.estoqueBaixo,
                                  ),
                                  FiltroEstoque.semEstoque => produtos.where(
                                    (p) => p.semEstoque,
                                  ),
                                })
                          .toList()
                        ..sort(
                          (a, b) =>
                              semAcento(a.nome).compareTo(semAcento(b.nome)),
                        );

                  if (filtrados.isEmpty) {
                    return ListView(
                      children: [
                        produtos.isEmpty
                            ? EstadoVazio(
                                icone: Icons.inventory_2_outlined,
                                titulo: 'Nenhum produto ainda',
                                dica: 'Cadastre o primeiro para poder vender.',
                                rotuloBotao: 'Cadastrar primeiro produto',
                                aoTocar: () => Navigator.of(context).push(
                                  MaterialPageRoute(
                                    builder: (_) =>
                                        const CadastroProdutoScreen(),
                                  ),
                                ),
                              )
                            : const EstadoVazio(
                                icone: Icons.search_off_outlined,
                                titulo: 'Nenhum produto nessa condição',
                              ),
                      ],
                    );
                  }

                  final grupos = <String, List<Produto>>{};
                  for (final p in filtrados) {
                    final c = p.nome.trim().isEmpty
                        ? '#'
                        : p.nome.trim()[0].toUpperCase();
                    (grupos[RegExp(r'[A-ZÀ-Ý]').hasMatch(c) ? c : '#'] ??= [])
                        .add(p);
                  }

                  return ListaPorGrupos<Produto>(
                    grupos: grupos,
                    recuo: 76,
                    cabecalho: CabecalhoGrupo(
                      '${filtrados.length} produto'
                      '${filtrados.length == 1 ? '' : 's'}'
                      '${podeSomar ? ' · toque para adicionar ao estoque' : ''}',
                    ),
                    linha: (produto) => _LinhaProduto(
                      produto: produto,
                      aoTocar: podeSomar
                          ? () => somarAoEstoque(
                              context,
                              ref,
                              id: produto.id,
                              nome: produto.nome,
                              codigo: produto.codigo,
                              estoque: produto.estoque,
                              titulo: 'Adicionar ao estoque',
                              motivo: 'Entrada pelo estoque (app)',
                            )
                          : null,
                    ),
                  );
                },
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _LinhaProduto extends ConsumerWidget {
  const _LinhaProduto({required this.produto, this.aoTocar});

  final Produto produto;
  final VoidCallback? aoTocar;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tema = Theme.of(context).textTheme;
    final foto = produto.temFoto
        ? ref.watch(fotoProdutoProvider(produto.id)).valueOrNull
        : null;
    final (String, Color)? estado = produto.semEstoque
        ? ('Sem estoque', VertexColors.erro)
        : produto.estoqueBaixo
        ? ('Abaixo do mínimo (${produto.estoqueMinimo})', VertexColors.alerta)
        : null;

    return InkWell(
      onTap: aoTocar,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        child: Row(
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: SizedBox(
                width: 48,
                height: 48,
                child: foto != null && foto.isNotEmpty
                    ? Image.memory(
                        foto,
                        fit: BoxFit.cover,
                        cacheWidth: 720,
                        filterQuality: FilterQuality.high,
                        gaplessPlayback: true,
                      )
                    : ProdutoSemFoto(nome: produto.nome),
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    nomeProduto(produto.nome),
                    style: tema.titleSmall,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${produto.codigo} · ${formatarMoeda(produto.precoEfetivo)}',
                    style: tema.bodySmall,
                  ),
                ],
              ),
            ),
            const SizedBox(width: 16),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  '${produto.estoque} un.',
                  style: tema.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                    color: estado?.$2,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
                if (estado != null) ...[
                  const SizedBox(height: 2),
                  Text(
                    estado.$1,
                    style: tema.labelSmall?.copyWith(
                      color: estado.$2,
                      letterSpacing: 0,
                    ),
                  ),
                ],
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// Quanto vale o estoque parado (preço de venda × quantidade). Respeita o olho.
class _CartaoValorEstoque extends StatelessWidget {
  const _CartaoValorEstoque({required this.produtos});

  final List<Produto> produtos;

  @override
  Widget build(BuildContext context) {
    final valor = produtos.fold<double>(
      0,
      (s, p) => s + p.precoVenda * (p.estoque > 0 ? p.estoque : 0),
    );
    final baixo = produtos.where((p) => p.estoqueBaixo && !p.semEstoque).length;
    final zerados = produtos.where((p) => p.semEstoque).length;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: VertexColors.primaria,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Valor em estoque',
            style: TextStyle(color: Colors.white70, fontSize: 13),
          ),
          ValorContando(
            valor: valor,
            builder: (_, v) => Text(
              moedaTela(v),
              style: const TextStyle(
                color: Colors.white,
                fontSize: 30,
                fontWeight: FontWeight.w700,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
          ),
          Text(
            '${produtos.length} produtos · $baixo acabando · $zerados sem estoque',
            style: const TextStyle(color: Colors.white70, fontSize: 13),
          ),
        ],
      ),
    );
  }
}
