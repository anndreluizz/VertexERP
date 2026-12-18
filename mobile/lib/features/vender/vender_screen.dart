import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/formatadores.dart';
import '../../models/produto.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import '../estoque/cadastro_produto_screen.dart'
    show CadastroProdutoScreen, LeitorCodigoScreen;
import '../estoque/estoque_provider.dart';
import '../caixas/caixa_acoes.dart';
import 'pagamento_screen.dart';
import 'venda_logica.dart';
import 'vender_provider.dart';

/// Passo 1 da venda: carrinho + busca/leitor de código + lista de produtos.
class VenderScreen extends ConsumerStatefulWidget {
  const VenderScreen({super.key});

  @override
  ConsumerState<VenderScreen> createState() => _VenderScreenState();
}

class _VenderScreenState extends ConsumerState<VenderScreen> {
  final _busca = TextEditingController();
  String _termo = '';
  String? _categoria; // null = todas

  @override
  void dispose() {
    _busca.dispose();
    super.dispose();
  }

  void _aviso(String texto) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(texto)));
  }

  void _adicionar(Produto p) {
    final erro = ref.read(carrinhoProvider.notifier).adicionar(p);
    if (erro != null) _aviso(erro);
  }

  Future<void> _lerCodigo(List<Produto> produtos) async {
    final codigo = await Navigator.of(context).push<String>(
      MaterialPageRoute(builder: (_) => const LeitorCodigoScreen()),
    );
    if (codigo == null || !mounted) return;

    final achado = produtos.where((p) => p.codigo == codigo).firstOrNull;
    if (achado == null) {
      _aviso('Nenhum produto com o código $codigo.');
    } else {
      _adicionar(achado);
    }
  }

  @override
  Widget build(BuildContext context) {
    final carrinho = ref.watch(carrinhoProvider);
    final produtosAsync = ref.watch(produtosProvider);
    final total = totalCarrinho(carrinho);
    final qtd = carrinho.fold(0, (s, i) => s + i.qtd);

    final produtos = [...?produtosAsync.valueOrNull]
      ..sort((a, b) => a.nome.toLowerCase().compareTo(b.nome.toLowerCase()));
    final termo = _termo.trim().toLowerCase();
    final categorias = {
      for (final p in produtos)
        if ((p.categoria ?? '').trim().isNotEmpty) p.categoria!.trim(),
    }.toList()..sort();
    // categoria apagada/sem produtos some da lista: volta pra "Todas"
    final categoria = categorias.contains(_categoria) ? _categoria : null;
    final filtrados = produtos
        .where(
          (p) =>
              (categoria == null || (p.categoria ?? '').trim() == categoria) &&
              (termo.isEmpty ||
                  p.nome.toLowerCase().contains(termo) ||
                  p.codigo.toLowerCase().contains(termo)),
        )
        .toList();

    final naCesta = {for (final i in carrinho) i.produtoId: i.qtd};

    final ultimo = carrinho.isEmpty ? null : carrinho.last;
    final caixaAsync = ref.watch(caixaAbertoProvider);
    // otimista: a pilula troca na hora, antes de o servidor responder
    final aberto =
        ref.watch(caixaOtimistaProvider) ?? (caixaAsync.value != null);

    return Scaffold(
      body: Column(
        children: [
          // Painel do caixa: total grande, ultimo item lido e busca.
          Container(
            padding: EdgeInsets.fromLTRB(
              16,
              MediaQuery.of(context).padding.top + 10,
              16,
              14,
            ),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [VertexColors.primaria, VertexColors.primariaHover],
              ),
              borderRadius: const BorderRadius.vertical(
                bottom: Radius.circular(28),
              ),
              boxShadow: [
                BoxShadow(
                  color: VertexColors.primaria.withValues(alpha: 0.35),
                  blurRadius: 20,
                  offset: const Offset(0, 8),
                ),
              ],
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    GestureDetector(
                      onTap: () => gerenciarCaixa(context, ref),
                      child: _PilulaCaixa(
                        icone: Icons.circle,
                        texto:
                            !caixaAsync.hasValue &&
                                ref.watch(caixaOtimistaProvider) == null
                            ? 'CAIXA…'
                            : !aberto
                            ? 'CAIXA FECHADO · ABRIR'
                            : 'CAIXA ABERTO · FECHAR',
                        corIcone: !aberto
                            ? const Color(0xFFFF6B6B)
                            : const Color(0xFF5BE49B),
                      ),
                    ),
                    const Spacer(),
                    if (qtd > 0)
                      _PilulaCaixa(
                        icone: Icons.shopping_bag_outlined,
                        texto: '$qtd ${qtd == 1 ? 'item' : 'itens'}',
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  'TOTAL DA VENDA',
                  style: TextStyle(
                    fontSize: 11.5,
                    letterSpacing: 1.4,
                    fontWeight: FontWeight.w700,
                    color: Colors.white.withValues(alpha: 0.7),
                  ),
                ),
                TweenAnimationBuilder<double>(
                  tween: Tween(end: total / 100),
                  duration: movimentoReduzido(context)
                      ? Duration.zero
                      : const Duration(milliseconds: 350),
                  curve: Curves.easeOutCubic,
                  builder: (_, v, _) => FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      formatarMoeda(v),
                      style: const TextStyle(
                        fontSize: 48,
                        height: 1.1,
                        fontWeight: FontWeight.w700,
                        color: Colors.white,
                        fontFeatures: tabular,
                      ),
                    ),
                  ),
                ),
                AnimatedSize(
                  duration: const Duration(milliseconds: 200),
                  alignment: Alignment.topCenter,
                  child: ultimo == null
                      ? const SizedBox(width: double.infinity)
                      : Container(
                          margin: const EdgeInsets.only(top: 8),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 8,
                          ),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.14),
                            borderRadius: BorderRadius.circular(16),
                          ),
                          child: Row(
                            children: [
                              const Icon(
                                Icons.check_circle_outlined,
                                size: 16,
                                color: Color(0xFF5BE49B),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  '${ultimo.qtd}× ${ultimo.nome}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.w700,
                                    fontSize: 13.5,
                                  ),
                                ),
                              ),
                              Text(
                                formatarMoeda(ultimo.preco * ultimo.qtd / 100),
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontWeight: FontWeight.w700,
                                  fontSize: 13.5,
                                  fontFeatures: tabular,
                                ),
                              ),
                            ],
                          ),
                        ),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _busca,
                        onChanged: (v) => setState(() => _termo = v),
                        decoration: InputDecoration(
                          hintText: 'Buscar produto ou código',
                          prefixIcon: const Icon(Icons.search_outlined),
                          filled: true,
                          fillColor: Colors.white,
                          contentPadding: const EdgeInsets.symmetric(
                            vertical: 0,
                          ),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(16),
                            borderSide: BorderSide.none,
                          ),
                          enabledBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(16),
                            borderSide: BorderSide.none,
                          ),
                          focusedBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(16),
                            borderSide: BorderSide.none,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    IconButton.filled(
                      tooltip: 'Ler código de barras',
                      style: IconButton.styleFrom(
                        minimumSize: const Size(52, 52),
                        backgroundColor: Colors.white,
                        foregroundColor: VertexColors.primaria,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                        ),
                      ),
                      onPressed: () => _lerCodigo(produtos),
                      icon: const Icon(Icons.qr_code_scanner_outlined),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 40,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              children: [
                ActionChip(
                  avatar: const Icon(Icons.add_outlined, size: 18),
                  label: const Text('Produto'),
                  onPressed: () async {
                    final novo = await Navigator.of(context).push<Produto>(
                      MaterialPageRoute(
                        builder: (_) =>
                            const CadastroProdutoScreen(voltarComProduto: true),
                      ),
                    );
                    ref.invalidate(produtosProvider);
                    if (novo != null && mounted) _adicionar(novo);
                  },
                ),
                const SizedBox(width: 8),
                ChoiceChip(
                  label: const Text('Todas'),
                  selected: categoria == null,
                  onSelected: (_) => setState(() => _categoria = null),
                ),
                for (final c in categorias) ...[
                  const SizedBox(width: 8),
                  ChoiceChip(
                    label: Text(c),
                    selected: categoria == c,
                    onSelected: (_) => setState(() => _categoria = c),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 8),
          Expanded(
            child: produtosAsync.isLoading && produtos.isEmpty
                ? const Padding(
                    padding: EdgeInsets.all(16),
                    child: SkeletonBox(height: 160, borderRadius: 14),
                  )
                : filtrados.isEmpty
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        produtosAsync.hasError && produtos.isEmpty
                            ? 'Não foi possível carregar os produtos. Puxe a tela para baixo para tentar de novo.'
                            : 'Nenhum produto encontrado.',
                      ),
                    ),
                  )
                : GridView.builder(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
                    gridDelegate:
                        const SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: 3,
                          mainAxisSpacing: 8,
                          crossAxisSpacing: 8,
                          childAspectRatio: 0.66,
                        ),
                    itemCount: filtrados.length,
                    itemBuilder: (_, k) => _CartaoProduto(
                      produto: filtrados[k],
                      qtdNoCarrinho: naCesta[filtrados[k].id] ?? 0,
                      aoTocar: () => _adicionar(filtrados[k]),
                    ),
                  ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Container(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          decoration: BoxDecoration(
            color: VertexColors.card,
            border: Border(top: BorderSide(color: VertexColors.borda)),
          ),
          child: Row(
            children: [
              Badge(
                isLabelVisible: qtd > 0,
                label: Text('$qtd'),
                child: IconButton.outlined(
                  tooltip: 'Ver carrinho',
                  style: IconButton.styleFrom(
                    minimumSize: const Size(56, 56),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(16),
                    ),
                  ),
                  onPressed: carrinho.isEmpty ? null : _verCarrinho,
                  icon: const Icon(Icons.shopping_cart_outlined),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: FilledButton(
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(0, 56),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(16),
                    ),
                  ),
                  onPressed: carrinho.isEmpty
                      ? null
                      : () => Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => const PagamentoScreen(),
                          ),
                        ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Text(
                        'COBRAR',
                        style: TextStyle(
                          fontWeight: FontWeight.w700,
                          letterSpacing: 1.2,
                        ),
                      ),
                      if (carrinho.isNotEmpty) ...[
                        const SizedBox(width: 8),
                        Text(
                          formatarMoeda(total / 100),
                          style: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.w700,
                            fontFeatures: tabular,
                          ),
                        ),
                      ],
                      const SizedBox(width: 8),
                      const Icon(Icons.arrow_forward_outlined),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  void _verCarrinho() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => Consumer(
        builder: (context, ref, _) {
          final itens = ref.watch(carrinhoProvider);
          if (itens.isEmpty) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (context.mounted) Navigator.of(context).pop();
            });
          }
          return ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(context).size.height * 0.7,
            ),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
              shrinkWrap: true,
              children: [for (final i in itens) _LinhaCarrinho(item: i)],
            ),
          );
        },
      ),
    );
  }
}

class _CartaoProduto extends ConsumerWidget {
  const _CartaoProduto({
    required this.produto,
    required this.qtdNoCarrinho,
    required this.aoTocar,
  });

  final Produto produto;
  final int qtdNoCarrinho;
  final VoidCallback aoTocar;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final p = produto;
    final foto = p.temFoto
        ? ref.watch(fotoProdutoProvider(p.id)).valueOrNull
        : null;
    final (rotulo, fundo, cor) = p.semEstoque
        ? ('Sem estoque', VertexColors.erroClaro, VertexColors.erro)
        : p.estoqueBaixo
        ? (
            'Acabando · ${p.estoque}',
            VertexColors.alertaClaro,
            VertexColors.alertaTexto,
          )
        : (
            '${p.estoque} em estoque',
            VertexColors.sucessoClaro,
            VertexColors.sucesso,
          );

    return Opacity(
      opacity: p.semEstoque ? 0.55 : 1,
      child: Card(
        margin: EdgeInsets.zero,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(
            color: qtdNoCarrinho > 0
                ? VertexColors.primaria
                : VertexColors.borda,
            width: qtdNoCarrinho > 0 ? 2 : 1,
          ),
        ),
        child: InkWell(
          onTap: aoTocar,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    foto != null && foto.isNotEmpty
                        ? Image.memory(
                            foto,
                            fit: BoxFit.cover,
                            cacheWidth: 720,
                            filterQuality: FilterQuality.high,
                            gaplessPlayback: true,
                          )
                        : ColoredBox(
                            color: VertexColors.fundo,
                            child: Icon(
                              Icons.inventory_2_outlined,
                              size: 38,
                              color: VertexColors.textoSecundario,
                            ),
                          ),
                    Positioned(
                      top: 6,
                      right: 6,
                      child: AnimatedScale(
                        scale: qtdNoCarrinho > 0 ? 1 : 0,
                        duration: movimentoReduzido(context)
                            ? Duration.zero
                            : const Duration(milliseconds: 220),
                        curve: Curves.easeOutBack,
                        child: CircleAvatar(
                          radius: 11,
                          backgroundColor: VertexColors.primaria,
                          child: Text(
                            '$qtdNoCarrinho',
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.w700,
                              fontSize: 11.5,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      p.nome,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      formatarMoeda(p.precoEfetivo),
                      style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w700,
                        color: VertexColors.primaria,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Selo(rotulo, fundo: fundo, cor: cor),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _LinhaCarrinho extends ConsumerWidget {
  const _LinhaCarrinho({required this.item});

  final ItemCarrinho item;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final carrinho = ref.read(carrinhoProvider.notifier);

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item.nome,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  Text(
                    '${formatarMoeda(item.preco / 100)} × ${item.qtd} = '
                    '${formatarMoeda(item.preco * item.qtd / 100)}',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: VertexColors.textoSecundario,
                    ),
                  ),
                ],
              ),
            ),
            IconButton(
              tooltip: item.qtd == 1 ? 'Tirar do carrinho' : 'Tirar um',
              onPressed: () => item.qtd == 1
                  ? carrinho.remover(item.produtoId)
                  : carrinho.mudar(item.produtoId, -1),
              icon: Icon(
                item.qtd == 1
                    ? Icons.delete_outline_outlined
                    : Icons.remove_outlined,
              ),
            ),
            Text(
              '${item.qtd}',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
            IconButton.filled(
              tooltip: 'Pôr mais um',
              onPressed: () => carrinho.mudar(item.produtoId, 1),
              icon: const Icon(Icons.add_outlined),
            ),
          ],
        ),
      ),
    );
  }
}

class _PilulaCaixa extends StatelessWidget {
  const _PilulaCaixa({required this.icone, required this.texto, this.corIcone});

  final IconData icone;
  final String texto;
  final Color? corIcone;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            icone,
            size: icone == Icons.circle ? 9 : 15,
            color: corIcone ?? Colors.white,
          ),
          const SizedBox(width: 8),
          Text(
            texto,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.8,
            ),
          ),
        ],
      ),
    );
  }
}
