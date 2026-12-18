import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/abas.dart';
import 'core/api_client.dart';
import 'core/providers.dart';
import 'features/caixas/caixa_acoes.dart';
import 'features/clientes/clientes_screen.dart';
import 'features/dashboard/dashboard_screen.dart';
import 'features/estoque/estoque_screen.dart';
import 'features/mais/mais_screen.dart';
import 'features/notificacoes/notificacoes_provider.dart';
import 'features/vender/vender_screen.dart';
import 'theme/barra_inferior.dart';
import 'theme/componentes.dart';
import 'theme/vertex_colors.dart';

/// Casca do app depois do login: Inicio, Clientes, Vender (botao do
/// meio), Estoque e Mais. Cada aba mantem seu proprio estado
/// (IndexedStack). "Mais" concentra o resto (Financeiro, Caixas,
/// Relatorios, Notificacoes...).
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key});

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell>
    with SingleTickerProviderStateMixin {
  static const _largura =
      270.0; // quanto a tela anda pro lado com o menu aberto
  late final _paginas = PageController(
    initialPage: abaValida(ref.read(abaSelecionadaProvider)),
  );
  late final _menu = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 280),
  );

  void _fecharMenu() => _menu.fling(velocity: -2.5);

  void _arrastarMenu(DragUpdateDetails d) =>
      _menu.value += d.delta.dx / _largura;

  void _soltarMenu(DragEndDetails d) {
    final v = d.primaryVelocity ?? 0;
    if (v.abs() > 300) {
      _menu.fling(velocity: v > 0 ? 2.5 : -2.5);
    } else {
      _menu.fling(velocity: _menu.value > 0.5 ? 2.5 : -2.5);
    }
  }

  @override
  void initState() {
    super.initState();

    // So dispara depois que a tela ja montou (evita usar `ref`/context
    // antes da arvore de widgets estar pronta).
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      // volta na aba onde o usuario parou da ultima vez
      final aba = await ref.read(storageProvider).lerAba();
      if (mounted && aba != null && _paginas.hasClients) {
        _paginas.jumpToPage(abaValida(aba));
        ref.read(abaSelecionadaProvider.notifier).state = abaValida(aba);
      }
      if (!mounted) return;

      final notificacoes = ref.read(notificacaoServiceProvider);

      notificacoes.registrarToken();

      notificacoes.ouvirMensagensEmPrimeiroPlano((titulo, corpo) {
        if (!mounted) return;

        ref.invalidate(notificacoesProvider);

        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$titulo — $corpo')));
      });

      final vigia = ref.read(vigiaNotificacoesProvider);
      _vigia = vigia;
      vigia.iniciar();
    });
  }

  VigiaNotificacoes? _vigia;

  @override
  void dispose() {
    // saiu da conta: para de consultar (evitaria 401 em loop)
    _vigia?.parar();
    _paginas.dispose();
    _menu.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final naoLidas = ref.watch(naoLidasProvider);
    final indice = abaValida(ref.watch(abaSelecionadaProvider));

    // toque na barra (ou atalho de outra tela) -> a pagina desliza ate la
    ref.listen<int>(abaSelecionadaProvider, (_, novo) {
      ref.read(storageProvider).salvarAba(abaValida(novo));
      final atual = _paginas.hasClients ? _paginas.page?.round() : null;
      if (atual != null && atual != abaValida(novo)) {
        _paginas.animateToPage(
          abaValida(novo),
          duration: const Duration(milliseconds: 320),
          curve: Curves.easeOutCubic,
        );
      }
    });

    const abas = <Widget>[
      DashboardScreen(),
      ClientesScreen(),
      VenderScreen(),
      EstoqueScreen(),
      MaisScreen(),
    ];

    final conteudo = Scaffold(
      body: Column(
        children: [
          // aviso de rede: aparece sozinho e some quando a conexao volta
          ValueListenableBuilder<bool>(
            valueListenable: semInternet,
            builder: (context, sem, _) => AnimatedSize(
              duration: const Duration(milliseconds: 200),
              child: sem
                  ? Material(
                      color: VertexColors.erro,
                      child: SafeArea(
                        bottom: false,
                        child: const Padding(
                          padding: EdgeInsets.symmetric(vertical: 8),
                          child: Center(
                            child: Text(
                              'Sem internet · mostrando os últimos dados salvos',
                              style: TextStyle(
                                color: Colors.white,
                                fontSize: 12.5,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                        ),
                      ),
                    )
                  : const SizedBox(width: double.infinity),
            ),
          ),
          Expanded(
            child: PageView(
              controller: _paginas,
              onPageChanged: (i) {
                if (ref.read(abaSelecionadaProvider) != i) {
                  ref.read(abaSelecionadaProvider.notifier).state = i;
                }
              },
              children: [for (final a in abas) _MantemVivo(child: a)],
            ),
          ),
        ],
      ),
      // pilula flutuante: desliza junto com as paginas
      bottomNavigationBar: AnimatedBuilder(
        animation: _paginas,
        builder: (context, _) => BarraInferior(
          selecionada: indice,
          posicao: _paginas.hasClients ? _paginas.page : null,
          aoSelecionar: (novo) =>
              ref.read(abaSelecionadaProvider.notifier).state = novo,
          naoLidas: naoLidas,
        ),
      ),
    );

    return ColoredBox(
      color: VertexColors.fundo,
      child: Stack(
        children: [
          _MenuLateral(
            aoEscolher: (aba) {
              ref.read(abaSelecionadaProvider.notifier).state = aba;
              _fecharMenu();
            },
            aoCaixa: () {
              _fecharMenu();
              gerenciarCaixa(context, ref);
            },
          ),
          // a tela inteira encolhe e e' empurrada pro lado/baixo
          AnimatedBuilder(
            animation: _menu,
            builder: (context, filho) {
              final t = Curves.easeOutCubic.transform(_menu.value.clamp(0, 1));
              return Transform(
                alignment: Alignment.centerLeft,
                transform: Matrix4.identity()
                  ..translateByDouble(_largura * t, 36 * t, 0, 1)
                  ..scaleByDouble(1 - 0.14 * t, 1 - 0.14 * t, 1, 1),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(28 * t),
                  child: Stack(
                    children: [
                      filho!,
                      // menu aberto: toque ou deslize pra esquerda volta
                      if (_menu.value > 0.01)
                        Positioned.fill(
                          child: GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onTap: _fecharMenu,
                            onHorizontalDragUpdate: _arrastarMenu,
                            onHorizontalDragEnd: _soltarMenu,
                          ),
                        ),
                    ],
                  ),
                ),
              );
            },
            child: conteudo,
          ),
          // borda esquerda: deslizar pra direita abre o menu
          Positioned(
            left: 0,
            top: 0,
            bottom: 0,
            width: 22,
            child: GestureDetector(
              behavior: HitTestBehavior.translucent,
              onHorizontalDragUpdate: _arrastarMenu,
              onHorizontalDragEnd: _soltarMenu,
            ),
          ),
        ],
      ),
    );
  }
}

/// Mantem cada aba viva ao deslizar (rolagem, busca, carrinho).
class _MantemVivo extends StatefulWidget {
  const _MantemVivo({required this.child});

  final Widget child;

  @override
  State<_MantemVivo> createState() => _MantemVivoState();
}

class _MantemVivoState extends State<_MantemVivo>
    with AutomaticKeepAliveClientMixin {
  // quanto a lista desta aba rolou: o CabecalhoTela encolhe com isso
  final _offset = ValueNotifier<double>(0);

  @override
  bool get wantKeepAlive => true;

  @override
  void dispose() {
    _offset.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return NotificationListener<ScrollNotification>(
      onNotification: (n) {
        if (n.depth == 0 && n.metrics.axis == Axis.vertical) {
          _offset.value = n.metrics.pixels < 0 ? 0 : n.metrics.pixels;
        }
        return false;
      },
      child: RolagemAba(offset: _offset, child: widget.child),
    );
  }
}

class _MenuLateral extends ConsumerWidget {
  const _MenuLateral({required this.aoEscolher, required this.aoCaixa});

  final ValueChanged<int> aoEscolher;
  final VoidCallback aoCaixa;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sessao = ref.watch(sessaoControllerProvider);

    Widget item(IconData icone, String texto, VoidCallback aoTocar) => ListTile(
      leading: Icon(icone, color: VertexColors.primaria),
      title: Text(texto, style: const TextStyle(fontWeight: FontWeight.w700)),
      onTap: aoTocar,
    );

    return SafeArea(
      child: SizedBox(
        width: 270,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 24, 24, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    sessao.usuario?.nome ?? '',
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  Text(
                    sessao.nomeLoja ?? '',
                    style: TextStyle(color: VertexColors.textoSecundario),
                  ),
                ],
              ),
            ),
            item(Icons.home_outlined, 'Início', () => aoEscolher(abaInicio)),
            item(
              Icons.people_outline_outlined,
              'Clientes',
              () => aoEscolher(abaClientes),
            ),
            item(
              Icons.shopping_cart_outlined,
              'Vender',
              () => aoEscolher(abaVender),
            ),
            item(
              Icons.inventory_2_outlined,
              'Estoque',
              () => aoEscolher(abaEstoque),
            ),
            item(Icons.more_horiz_outlined, 'Mais', () => aoEscolher(abaMais)),
            const Divider(),
            item(Icons.point_of_sale_outlined, 'Abrir / fechar caixa', aoCaixa),
          ],
        ),
      ),
    );
  }
}
