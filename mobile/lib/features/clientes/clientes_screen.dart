import 'package:flutter/material.dart';
import '../../theme/busca_expansivel.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/texto.dart';

import '../../core/privacidade.dart';
import '../../theme/componentes.dart';
import '../../theme/lista_agrupada.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import 'cliente_detalhe_screen.dart';
import 'clientes_provider.dart';
import 'novo_cliente_screen.dart';

enum _Ordem { maiorSaldo, maisAtrasado, nome }

extension on _Ordem {
  String get rotulo => switch (this) {
    _Ordem.maiorSaldo => 'Maior saldo no caderno',
    _Ordem.maisAtrasado => 'Mais tempo sem pagar',
    _Ordem.nome => 'Nome (A-Z)',
  };
}

class ClientesScreen extends ConsumerStatefulWidget {
  const ClientesScreen({super.key});

  @override
  ConsumerState<ClientesScreen> createState() => _ClientesScreenState();
}

class _ClientesScreenState extends ConsumerState<ClientesScreen> {
  _Ordem _ordem = _Ordem.nome;

  Future<void> _escolherOrdem() async {
    final escolhida = await showModalBottomSheet<_Ordem>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final ordem in _Ordem.values)
              ListTile(
                title: Text(ordem.rotulo),
                trailing: ordem == _ordem
                    ? Icon(Icons.check_outlined, color: VertexColors.primaria)
                    : null,
                onTap: () => Navigator.of(context).pop(ordem),
              ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
    if (escolhida != null) setState(() => _ordem = escolhida);
  }

  Future<void> _atualizar() async {
    ref.invalidate(clientesProvider);
    ref.invalidate(movimentosFiadoProvider);
    await ref.read(clientesComAnaliseProvider.future);
  }

  @override
  Widget build(BuildContext context) {
    final busca = ref.watch(buscaClientesProvider);
    final filtro = ref.watch(filtroClientesProvider);
    final dadosAsync = ref.watch(clientesComAnaliseProvider);
    final todos = dadosAsync.valueOrNull ?? const [];

    final totalFiado = todos.fold<double>(
      0,
      (s, c) => s + (c.analise.devendo ? c.analise.saldoDevedor : 0),
    );

    return Scaffold(
      floatingActionButton:
          ref.watch(sessaoControllerProvider).usuario?.podeCadastrarCliente ??
              true
          ? FloatingActionButton(
              tooltip: 'Novo cliente',
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => const NovoClienteScreen()),
              ),
              child: const Icon(Icons.person_add_alt_1_outlined),
            )
          : null,
      body: SafeArea(
        bottom: false,
        child: Column(
          children: [
            CabecalhoTela(
              titulo: 'Clientes',
              // Vendedor ve o saldo de cada cliente, nao o total da loja
              subtitulo: !dadosAsync.hasValue
                  ? null
                  : (ref.watch(sessaoControllerProvider).usuario?.financeiro ??
                        true)
                  ? '${todos.length} cadastrados · '
                        '${moedaTela(totalFiado)} no fiado'
                  : '${todos.length} cadastrados',
              acao: BotaoIcone(
                icone: Icons.sort_outlined,
                dica: 'Ordenar: ${_ordem.rotulo}',
                aoTocar: _escolherOrdem,
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: BuscaExpansivel(
                textoInicial: busca,
                dica: 'Buscar por nome, apelido ou telefone',
                aoMudar: (valor) =>
                    ref.read(buscaClientesProvider.notifier).state = valor,
              ),
            ),
            SizedBox(
              height: 44,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 16),
                itemCount: FiltroClientes.values.length,
                separatorBuilder: (_, _) => const SizedBox(width: 8),
                itemBuilder: (context, i) {
                  final opcao = FiltroClientes.values[i];
                  final qtd = dadosAsync.hasValue
                      ? todos.where(opcao.aplica).length
                      : null;
                  return ChipFiltro(
                    rotulo: qtd == null
                        ? opcao.rotulo
                        : '${opcao.rotulo} · $qtd',
                    ligado: opcao == filtro,
                    aoTocar: () =>
                        ref.read(filtroClientesProvider.notifier).state = opcao,
                  );
                },
              ),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _atualizar,
                child: dadosAsync.when(
                  loading: () => const SkeletonList(),
                  error: (erro, _) => ListView(
                    children: [
                      const SizedBox(height: 80),
                      const Center(
                        child: Text(
                          'Não foi possível carregar os clientes. Puxe a tela para baixo para tentar de novo.',
                        ),
                      ),
                      const SizedBox(height: 16),
                      Center(
                        child: OutlinedButton(
                          onPressed: _atualizar,
                          child: const Text('Tentar de novo'),
                        ),
                      ),
                    ],
                  ),
                  data: (lista) {
                    final termo = _normalizar(busca.trim());
                    final filtrados = lista
                        .where(filtro.aplica)
                        .where(
                          (c) =>
                              termo.isEmpty ||
                              _normalizar(c.cliente.nome).contains(termo) ||
                              (c.cliente.telefone ?? '').contains(termo),
                        )
                        .toList();
                    _ordenar(filtrados);

                    if (filtrados.isEmpty) {
                      return ListView(
                        children: [
                          lista.isEmpty
                              ? EstadoVazio(
                                  icone: Icons.people_outline_outlined,
                                  titulo: 'Nenhum cliente ainda',
                                  dica:
                                      'Cadastre o primeiro para anotar o caderno.',
                                  rotuloBotao: 'Cadastrar primeiro cliente',
                                  aoTocar: () => Navigator.of(context).push(
                                    MaterialPageRoute(
                                      builder: (_) => const NovoClienteScreen(),
                                    ),
                                  ),
                                )
                              : const EstadoVazio(
                                  icone: Icons.search_off_outlined,
                                  titulo: 'Nenhum cliente encontrado',
                                  dica: 'Tente outro nome ou toque em “Todos”.',
                                ),
                        ],
                      );
                    }

                    // A-Z: uma letra de cada vez, com o grupo embaixo
                    final grupos = <String, List<ClienteComAnalise>>{};
                    if (_ordem == _Ordem.nome) {
                      for (final c in filtrados) {
                        final t = _normalizar(c.cliente.nome.trim());
                        final letra = t.isEmpty
                            ? '#'
                            : (RegExp(r'[a-z]').hasMatch(t[0])
                                  ? t[0].toUpperCase()
                                  : '#');
                        (grupos[letra] ??= []).add(c);
                      }
                    } else {
                      grupos[''] = filtrados;
                    }

                    return ListaPorGrupos<ClienteComAnalise>(
                      grupos: grupos,
                      recuo: 68,
                      linha: (item) => _LinhaCliente(item: item),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _ordenar(List<ClienteComAnalise> lista) {
    switch (_ordem) {
      case _Ordem.maiorSaldo:
        lista.sort(
          (a, b) => b.analise.saldoDevedor.compareTo(a.analise.saldoDevedor),
        );
      case _Ordem.maisAtrasado:
        lista.sort(
          (a, b) => (b.analise.diasEmAtraso ?? -1).compareTo(
            a.analise.diasEmAtraso ?? -1,
          ),
        );
      case _Ordem.nome:
        lista.sort(
          (a, b) => _normalizar(
            a.cliente.nome,
          ).compareTo(_normalizar(b.cliente.nome)),
        );
    }
  }
}

String _normalizar(String texto) => semAcento(texto);

String _tempo(int? dias) {
  if (dias == null) return '';
  if (dias == 0) return 'hoje';
  if (dias == 1) return 'ontem';
  return 'há $dias dias';
}

class _LinhaCliente extends StatelessWidget {
  const _LinhaCliente({required this.item});

  final ClienteComAnalise item;

  @override
  Widget build(BuildContext context) {
    final analise = item.analise;
    final (fundo, cor, corBarra) = coresStatusCliente(analise.status);
    final uso = item.usoLimite;

    final ultimaMov = analise.ultimaMovimentacao;
    final diasSemMov = ultimaMov == null
        ? null
        : DateTime.now().difference(ultimaMov).inDays.clamp(0, 99999);
    final detalhe = [
      if (uso != null) '${(uso * 100).round()}% do limite',
      if (diasSemMov != null) _tempo(diasSemMov),
    ].join(' · ');

    return InkWell(
      onTap: () => Navigator.of(context).push(
        MaterialPageRoute(
          builder: (context) =>
              ClienteDetalheScreen(clienteId: item.cliente.id),
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        child: Row(
          children: [
            AvatarIniciais(nome: item.cliente.nome, fundo: fundo, cor: cor),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    nomePessoa(item.cliente.nome),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    analise.textoPagouHa,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: analise.diasDesdeUltimoPagamento == null
                          ? VertexColors.textoSecundario
                          : cor,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      if (uso != null) ...[
                        Expanded(
                          child: BarraProgresso(fracao: uso, cor: corBarra),
                        ),
                        const SizedBox(width: 8),
                      ],
                      Flexible(
                        flex: uso != null ? 0 : 1,
                        child: Text(
                          detalhe,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 12,
                            color: VertexColors.textoSecundario,
                            fontFeatures: tabular,
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 16),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  moedaTela(analise.devendo ? analise.saldoDevedor : 0),
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    fontFeatures: tabular,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
