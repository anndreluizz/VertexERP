import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/abas.dart';
import '../../core/cliente_analise.dart';
import '../../core/formatadores.dart';
import '../../core/privacidade.dart';
import '../../core/providers.dart';
import '../../models/dashboard_resumo.dart';
import '../../models/venda.dart';
import '../../theme/animacoes.dart';
import '../../theme/componentes.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import '../../theme/vertex_theme.dart';
import '../aprovacoes/aprovacoes_provider.dart';
import '../aprovacoes/aprovacoes_screen.dart';
import '../clientes/clientes_provider.dart';
import '../financeiro/financeiro_screen.dart';
import '../notificacoes/notificacoes_provider.dart';
import '../notificacoes/notificacoes_screen.dart';
import '../relatorios/relatorios_screen.dart';
import '../vendas/vendas_provider.dart';
import '../vendas/movimento_screen.dart';
import 'dashboard_provider.dart';

/// Recorte simples de "tempo real": sem WebSocket, so re-busca os
/// dados sozinho a cada X segundos enquanto a tela esta aberta -- o
/// suficiente pra um pagamento feito no Desktop aparecer no celular
/// sem precisar puxar pra atualizar.
const _intervaloAutoAtualizacao = Duration(seconds: 20);

const _textoSobreAzul = Color(0xFFC7D2E3);

class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({super.key});

  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(_intervaloAutoAtualizacao, (_) {
      ref.invalidate(dashboardProvider);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _atualizar() async {
    ref.invalidate(vendasProvider);
    ref.invalidate(movimentosFiadoProvider);
    ref.invalidate(aprovacoesPendentesProvider);
    await ref.refresh(dashboardProvider.future).then((_) {});
  }

  void _irPara(int aba, {FiltroClientes? filtro}) {
    if (filtro != null) {
      ref.read(filtroClientesProvider.notifier).state = filtro;
    }
    ref.read(abaSelecionadaProvider.notifier).state = aba;
  }

  void _abrir(Widget tela) {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => tela));
  }

  @override
  Widget build(BuildContext context) {
    final resumoAsync = ref.watch(dashboardProvider);
    final financeiro =
        ref.watch(sessaoControllerProvider).usuario?.financeiro ?? true;

    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _atualizar,
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            _Topo(
              deCache: resumoAsync.valueOrNull?.deCache == true,
              atualizadoEm: resumoAsync.valueOrNull?.atualizadoEm,
              aoAbrirNotificacoes: () => _abrir(const NotificacoesScreen()),
            ),
            // Sem Transform: parte deslocada para fora da caixa perde o toque
            // (o olho ficava morto). A faixa azul vai atrás do cartão.
            Stack(
              children: [
                Positioned(
                  top: 0,
                  left: 0,
                  right: 0,
                  height: 76,
                  child: ColoredBox(
                    color: VertexColors.escuro
                        ? VertexColors.card
                        : VertexColors.sidebar,
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: resumoAsync.when(
                    loading: () =>
                        const SkeletonBox(height: 220, borderRadius: 20),
                    error: (erro, _) => _ErroCarregar(
                      aoTentar: () => ref.invalidate(dashboardProvider),
                    ),
                    data: (carregado) =>
                        _CartaoVendasHoje(resumo: carregado.resumo),
                  ),
                ),
              ],
            ),
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: entradaEscalonada([
                  _AtalhosRapidos(
                    aoVender: () => _irPara(abaVender),
                    aoReceber: () => _irPara(abaClientes),
                    aoLembrar: () => _irPara(
                      abaClientes,
                      filtro: FiltroClientes.inadimplentes,
                    ),
                    aoProdutos: () => _irPara(abaEstoque),
                    aoPagar: financeiro
                        ? () => _abrir(const FinanceiroScreen())
                        : null,
                    aoRelatorio: financeiro
                        ? () => _abrir(const RelatoriosScreen())
                        : null,
                  ),
                  if (resumoAsync.valueOrNull?.resumo case final resumo?)
                    _Atencao(
                      resumo: resumo,
                      aoInadimplentes: () => _irPara(
                        abaClientes,
                        filtro: FiltroClientes.inadimplentes,
                      ),
                      aoContas: () => _abrir(const FinanceiroScreen()),
                      aoAprovacoes: () => _abrir(const AprovacoesScreen()),
                    ),
                  if (financeiro)
                    _FiadoDaLoja(
                      recebidoHoje:
                          resumoAsync.valueOrNull?.resumo.fiadoRecebidoHoje,
                      aoTocar: () => _irPara(abaClientes),
                    ),
                ]),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

String _saudacao() {
  final hora = DateTime.now().hour;
  if (hora < 12) return 'Bom dia';
  if (hora < 18) return 'Boa tarde';
  return 'Boa noite';
}

const _diasSemana = [
  'Segunda',
  'Terça',
  'Quarta',
  'Quinta',
  'Sexta',
  'Sábado',
  'Domingo',
];
const _meses = [
  'janeiro',
  'fevereiro',
  'março',
  'abril',
  'maio',
  'junho',
  'julho',
  'agosto',
  'setembro',
  'outubro',
  'novembro',
  'dezembro',
];

class _Topo extends ConsumerWidget {
  const _Topo({
    required this.deCache,
    required this.atualizadoEm,
    required this.aoAbrirNotificacoes,
  });

  final bool deCache;
  final DateTime? atualizadoEm;
  final VoidCallback aoAbrirNotificacoes;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sessao = ref.watch(sessaoControllerProvider);
    final naoLidas = ref.watch(naoLidasProvider);
    final primeiroNome = sessao.usuario?.nome.split(' ').first ?? '';
    final hoje = DateTime.now();
    final data =
        '${_diasSemana[hoje.weekday - 1]}, ${hoje.day} de ${_meses[hoje.month - 1]}';

    final status = deCache && atualizadoEm != null
        ? 'Sem conexão · dados atualizados ${formatarQuando(atualizadoEm!)}'
        : '${sessao.nomeLoja ?? 'Loja'} conectada';

    return Container(
      color: VertexColors.escuro ? VertexColors.card : VertexColors.sidebar,
      padding: EdgeInsets.fromLTRB(
        24,
        MediaQuery.of(context).padding.top + 18,
        16,
        20,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 40,
                height: 40,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: VertexPaleta.claro.primaria,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: const Text(
                  'V',
                  style: TextStyle(
                    fontFamily: VertexTheme.fonteDisplay,
                    fontWeight: FontWeight.w700,
                    fontSize: 18,
                    color: Colors.white,
                  ),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      data,
                      style: const TextStyle(
                        fontSize: 13,
                        color: _textoSobreAzul,
                      ),
                    ),
                    Text(
                      primeiroNome.isEmpty
                          ? _saudacao()
                          : '${_saudacao()}, $primeiroNome',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontFamily: VertexTheme.fonteDisplay,
                        fontWeight: FontWeight.w700,
                        fontSize: 20,
                        color: Colors.white,
                      ),
                    ),
                  ],
                ),
              ),
              Material(
                color: const Color(0xFF1C3357),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16),
                  side: const BorderSide(color: Color(0xFF24406B)),
                ),
                child: InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: aoAbrirNotificacoes,
                  child: SizedBox(
                    width: 44,
                    height: 44,
                    child: Badge(
                      isLabelVisible: naoLidas > 0,
                      label: Text(naoLidas > 99 ? '99+' : '$naoLidas'),
                      offset: const Offset(-4, 4),
                      child: const Center(
                        child: Icon(
                          Icons.notifications_none_outlined,
                          color: Colors.white,
                          size: 22,
                          semanticLabel: 'Notificações',
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Container(
                width: 8,
                height: 8,
                decoration: BoxDecoration(
                  color: deCache
                      ? const Color(0xFFD69A3E)
                      : const Color(0xFF3FBFA0),
                  shape: BoxShape.circle,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  status,
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: _textoSobreAzul,
                  ),
                ),
              ),
              const _SeletorLoja(),
            ],
          ),
        ],
      ),
    );
  }
}

/// "Todas as lojas / Matriz / Filial" -- so' pra quem nao e' preso a
/// uma loja e com mais de uma loja cadastrada. Filtra o app inteiro
/// (ver lojaFiltroProvider).
class _SeletorLoja extends ConsumerWidget {
  const _SeletorLoja();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final presoALoja =
        ref.watch(sessaoControllerProvider).usuario?.lojaId != null;
    final lojas = ref.watch(lojasProvider).valueOrNull ?? const [];
    if (presoALoja || lojas.length < 2) return const SizedBox.shrink();

    final escolhida = ref.watch(lojaEscolhidaProvider);
    final nome =
        lojas.where((l) => l.id == escolhida).firstOrNull?.nome ??
        'Todas as lojas';

    Future<void> escolher() async {
      final opcoes = [(id: null as int?, nome: 'Todas as lojas'), ...lojas];
      final id = await showModalBottomSheet<int>(
        context: context,
        builder: (context) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final loja in opcoes)
                ListTile(
                  title: Text(loja.nome),
                  trailing: loja.id == escolhida
                      ? Icon(Icons.check_outlined, color: VertexColors.primaria)
                      : null,
                  // -1 = todas (pop(null) e' o mesmo que fechar sem escolher)
                  onTap: () => Navigator.of(context).pop(loja.id ?? -1),
                ),
              const SizedBox(height: 8),
            ],
          ),
        ),
      );
      if (id != null) {
        ref.read(lojaEscolhidaProvider.notifier).state = id == -1 ? null : id;
      }
    }

    return InkWell(
      borderRadius: BorderRadius.circular(16),
      onTap: escolher,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        decoration: BoxDecoration(
          color: const Color(0xFF1C3357),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: const Color(0xFF24406B)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.storefront_outlined,
              size: 16,
              color: Colors.white,
            ),
            const SizedBox(width: 8),
            Text(
              nome,
              style: const TextStyle(fontSize: 12.5, color: Colors.white),
            ),
            const Icon(
              Icons.expand_more_outlined,
              size: 18,
              color: Colors.white,
            ),
          ],
        ),
      ),
    );
  }
}

class _ErroCarregar extends StatelessWidget {
  const _ErroCarregar({required this.aoTentar});

  final VoidCallback aoTentar;

  @override
  Widget build(BuildContext context) {
    return _Cartao(
      child: Column(
        children: [
          Icon(
            Icons.cloud_off_outlined,
            size: 32,
            color: VertexColors.textoTerciario,
          ),
          const SizedBox(height: 8),
          const Text(
            'Não foi possível carregar os dados agora. Puxe a tela para baixo para tentar de novo.',
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 16),
          OutlinedButton(
            onPressed: aoTentar,
            child: const Text('Tentar de novo'),
          ),
        ],
      ),
    );
  }
}

class _Cartao extends StatelessWidget {
  const _Cartao({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: VertexColors.card,
        borderRadius: BorderRadius.circular(16),
        border: VertexColors.escuro
            ? Border.all(color: VertexColors.borda)
            : null,
        boxShadow: VertexColors.escuro
            ? null
            : const [
                BoxShadow(
                  color: Color(0x0F16213B),
                  blurRadius: 2,
                  offset: Offset(0, 1),
                ),
                BoxShadow(
                  color: Color(0x1416213B),
                  blurRadius: 24,
                  offset: Offset(0, 6),
                ),
              ],
      ),
      child: child,
    );
  }
}

/// Total vendido por dia nos ultimos 7 dias (hoje por ultimo).
List<double> _ultimos7Dias(List<Venda> vendas) {
  final agora = DateTime.now();
  final hoje = DateTime(agora.year, agora.month, agora.day);
  final totais = List<double>.filled(7, 0);
  for (final v in vendas) {
    if (v.status == 'CANCELADA') continue;
    final dia = DateTime(v.data.year, v.data.month, v.data.day);
    final atras = hoje.difference(dia).inDays;
    if (atras >= 0 && atras < 7) totais[6 - atras] += v.valorTotal;
  }
  return totais;
}

class _CartaoVendasHoje extends ConsumerWidget {
  const _CartaoVendasHoje({required this.resumo});

  final DashboardResumo resumo;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final vendas = ref.watch(vendasProvider).valueOrNull;
    final dias = vendas == null ? null : _ultimos7Dias(vendas);
    final ontem = dias?[5];

    String? variacao;
    var subiu = true;
    if (ontem != null && ontem > 0) {
      final pct = ((resumo.vendasHoje - ontem) / ontem * 100).round();
      subiu = pct >= 0;
      variacao = '${subiu ? '+' : ''}$pct% vs ontem';
    }

    return Semantics(
      button: true,
      child: GestureDetector(
        onTap: () => Navigator.of(
          context,
        ).push(MaterialPageRoute(builder: (_) => const MovimentoScreen())),
        child: _Cartao(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Text(
                              'VENDIDO HOJE',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                letterSpacing: 0.6,
                                color: VertexColors.textoSecundario,
                              ),
                            ),
                            const BotaoOlhoValores(compacto: true),
                          ],
                        ),
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          alignment: Alignment.centerLeft,
                          child: ValorContando(
                            valor: resumo.vendasHoje,
                            builder: (context, v) => Text(
                              moedaTela(v),
                              style: TextStyle(
                                fontFamily: VertexTheme.fonteDisplay,
                                fontSize: 34,
                                fontWeight: FontWeight.w700,
                                height: 1.1,
                                color: VertexColors.texto,
                                fontFeatures: tabular,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (variacao != null)
                    Selo(
                      variacao,
                      fundo: subiu
                          ? VertexColors.sucessoClaro
                          : VertexColors.erroClaro,
                      cor: subiu ? VertexColors.sucesso : VertexColors.erro,
                    ),
                ],
              ),
              const SizedBox(height: 16),
              const SizedBox(height: 4),
              Divider(color: VertexColors.borda, height: 1),
              const SizedBox(height: 16),
              Row(
                children: [
                  _Numero(
                    rotulo: 'Vendas',
                    valor: '${resumo.vendasHojeQtd}',
                    numero: resumo.vendasHojeQtd.toDouble(),
                  ),
                  _Numero(
                    rotulo: 'Ticket médio',
                    valor: moedaTela(resumo.ticketMedio),
                    numero: resumo.ticketMedio.toDouble(),
                  ),
                  _Numero(
                    rotulo: 'No mês',
                    valor: moedaTela(resumo.vendasMes),
                    numero: resumo.vendasMes.toDouble(),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Numero extends StatelessWidget {
  const _Numero({required this.rotulo, required this.valor, this.numero});

  final String rotulo;
  final String valor;

  /// Se vier, o texto conta de 0 ate o numero (formatado por [valor]).
  final double? numero;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            rotulo,
            style: TextStyle(fontSize: 12, color: VertexColors.textoSecundario),
          ),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: ValorContando(
              valor: numero ?? 0,
              builder: (context, v) => Text(
                numero == null
                    ? valor
                    : valor.contains('R\$') || valor == mascaraValor
                    ? moedaTela(v)
                    : '${v.round()}',
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  fontFeatures: tabular,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _AtalhosRapidos extends StatelessWidget {
  const _AtalhosRapidos({
    required this.aoVender,
    required this.aoReceber,
    required this.aoLembrar,
    required this.aoProdutos,
    this.aoPagar,
    this.aoRelatorio,
  });

  final VoidCallback aoVender;
  final VoidCallback aoReceber;
  final VoidCallback aoLembrar;
  final VoidCallback aoProdutos;
  // null = Vendedor (sem financeiro.ver): o atalho some
  final VoidCallback? aoPagar;
  final VoidCallback? aoRelatorio;

  @override
  Widget build(BuildContext context) {
    final claro = !VertexColors.escuro;
    final itens = <Widget>[
      _Atalho(
        icone: Icons.shopping_cart_outlined,
        rotulo: 'Nova venda',
        fundo: VertexColors.primaria,
        cor: Colors.white,
        destaque: true,
        aoTocar: aoVender,
      ),
      _Atalho(
        icone: Icons.payments_outlined,
        rotulo: 'Receber fiado',
        fundo: VertexColors.sucessoClaro,
        cor: claro ? VertexColors.secundaria : VertexColors.sucesso,
        aoTocar: aoReceber,
      ),
      _Atalho(
        icone: Icons.chat_outlined,
        rotulo: 'Lembretes',
        fundo: VertexColors.primariaClara,
        cor: claro ? VertexColors.primaria : VertexColors.texto,
        aoTocar: aoLembrar,
      ),
      if (aoPagar case final aoPagar?)
        _Atalho(
          icone: Icons.receipt_long_outlined,
          rotulo: 'Pagar conta',
          fundo: VertexColors.alertaClaro,
          cor: VertexColors.alertaTexto,
          aoTocar: aoPagar,
        ),
      if (aoRelatorio case final aoRelatorio?)
        _Atalho(
          icone: Icons.bar_chart_outlined,
          rotulo: 'Relatórios',
          fundo: VertexColors.card,
          cor: VertexColors.texto,
          borda: true,
          aoTocar: aoRelatorio,
        ),
      _Atalho(
        icone: Icons.inventory_2_outlined,
        rotulo: 'Produtos',
        fundo: VertexColors.card,
        cor: VertexColors.texto,
        borda: true,
        aoTocar: aoProdutos,
      ),
    ];

    return SizedBox(
      height: 104,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
        itemCount: itens.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        // cada atalho "pula" um depois do outro
        itemBuilder: (_, i) => EntradaSuave(
          atraso: Duration(milliseconds: 80 * i),
          child: itens[i],
        ),
      ),
    );
  }
}

class _Atalho extends StatelessWidget {
  const _Atalho({
    required this.icone,
    required this.rotulo,
    required this.fundo,
    required this.cor,
    required this.aoTocar,
    this.borda = false,
    this.destaque = false,
  });

  final IconData icone;
  final String rotulo;
  final Color fundo;
  final Color cor;
  final VoidCallback aoTocar;
  final bool borda;
  final bool destaque;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 76,
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: aoTocar,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(
            children: [
              Container(
                width: 56,
                height: 56,
                decoration: BoxDecoration(
                  color: fundo,
                  borderRadius: BorderRadius.circular(16),
                  border: borda ? Border.all(color: VertexColors.borda) : null,
                  boxShadow: destaque
                      ? [
                          BoxShadow(
                            color: fundo.withValues(alpha: 0.35),
                            blurRadius: 10,
                            offset: const Offset(0, 4),
                          ),
                        ]
                      : null,
                ),
                child: Icon(icone, color: cor, size: 24),
              ),
              const SizedBox(height: 8),
              Text(
                rotulo,
                textAlign: TextAlign.center,
                maxLines: 2,
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: destaque ? FontWeight.w700 : FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ItemAtencao {
  const _ItemAtencao({
    required this.icone,
    required this.fundo,
    required this.cor,
    required this.titulo,
    required this.detalhe,
    required this.aoTocar,
  });

  final IconData icone;
  final Color fundo;
  final Color cor;
  final String titulo;
  final String detalhe;
  final VoidCallback aoTocar;
}

class _Atencao extends ConsumerWidget {
  const _Atencao({
    required this.resumo,
    required this.aoInadimplentes,
    required this.aoContas,
    required this.aoAprovacoes,
  });

  final DashboardResumo resumo;
  final VoidCallback aoInadimplentes;
  final VoidCallback aoContas;
  final VoidCallback aoAprovacoes;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final analises = ref.watch(analisesClientesProvider).valueOrNull;
    // operador sem permissao de aprovar recebe erro aqui: so nao mostra
    final aprovacoes = ref.watch(aprovacoesPendentesProvider).valueOrNull;

    final inadimplentes = analises?.values.where((a) => a.inadimplente) ?? [];
    final valorInadimplente = inadimplentes.fold<double>(
      0,
      (s, a) => s + a.saldoDevedor,
    );

    final itens = <_ItemAtencao>[
      if (inadimplentes.isNotEmpty)
        _ItemAtencao(
          icone: Icons.schedule_outlined,
          fundo: VertexColors.erroClaro,
          cor: VertexColors.erro,
          titulo:
              '${inadimplentes.length} ${inadimplentes.length == 1 ? 'cliente' : 'clientes'} em aberto há muito tempo',
          detalhe:
              'Mais de $prazoInadimplenciaDias dias sem pagar · '
              '${moedaTela(valorInadimplente)}',
          aoTocar: aoInadimplentes,
        ),
      if (resumo.contasVencidasQtd > 0)
        _ItemAtencao(
          icone: Icons.event_busy_outlined,
          fundo: VertexColors.erroClaro,
          cor: VertexColors.erro,
          titulo:
              '${resumo.contasVencidasQtd} ${resumo.contasVencidasQtd == 1 ? 'conta vencida' : 'contas vencidas'}',
          detalhe: '${moedaTela(resumo.contasVencidasValor)} em atraso',
          aoTocar: aoContas,
        ),
      if (resumo.contasVencendoHojeQtd > 0)
        _ItemAtencao(
          icone: Icons.event_outlined,
          fundo: VertexColors.alertaClaro,
          cor: VertexColors.alertaTexto,
          titulo:
              '${resumo.contasVencendoHojeQtd} ${resumo.contasVencendoHojeQtd == 1 ? 'conta vence hoje' : 'contas vencem hoje'}',
          detalhe: moedaTela(resumo.contasVencendoHojeValor),
          aoTocar: aoContas,
        ),
      if (aprovacoes != null && aprovacoes.isNotEmpty)
        _ItemAtencao(
          icone: Icons.verified_user_outlined,
          fundo: VertexColors.primariaClara,
          cor: VertexColors.escuro ? VertexColors.texto : VertexColors.primaria,
          titulo:
              '${aprovacoes.length} ${aprovacoes.length == 1 ? 'pedido para aprovar' : 'pedidos para aprovar'}',
          detalhe: aprovacoes.first.descricao,
          aoTocar: aoAprovacoes,
        ),
      if (resumo.estoqueBaixo > 0)
        _ItemAtencao(
          icone: Icons.inventory_2_outlined,
          fundo: VertexColors.alertaClaro,
          cor: VertexColors.alertaTexto,
          titulo:
              '${resumo.estoqueBaixo} ${resumo.estoqueBaixo == 1 ? 'produto com estoque baixo' : 'produtos com estoque baixo'}',
          detalhe: 'Veja em Estoque',
          aoTocar: () =>
              ref.read(abaSelecionadaProvider.notifier).state = abaEstoque,
        ),
    ];

    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 24, 16, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TituloSecao(
            'Precisa da sua atenção',
            resumo: itens.isEmpty
                ? null
                : '${itens.length} ${itens.length == 1 ? 'item' : 'itens'}',
          ),
          if (itens.isEmpty)
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: VertexColors.sucessoClaro,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Row(
                children: [
                  Icon(
                    Icons.check_circle_outline_outlined,
                    color: VertexColors.sucesso,
                  ),
                  const SizedBox(width: 8),
                  const Expanded(
                    child: Text('Tudo em dia por aqui. Nada pendente agora.'),
                  ),
                ],
              ),
            )
          else
            Card(
              clipBehavior: Clip.antiAlias,
              child: Column(
                children: [
                  for (var i = 0; i < itens.length; i++) ...[
                    if (i > 0) const Divider(indent: 66),
                    _LinhaAtencao(item: itens[i]),
                  ],
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _LinhaAtencao extends StatelessWidget {
  const _LinhaAtencao({required this.item});

  final _ItemAtencao item;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: item.aoTocar,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: item.fundo,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Icon(item.icone, color: item.cor, size: 20),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item.titulo,
                    style: const TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  Text(
                    item.detalhe,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 13,
                      color: VertexColors.textoSecundario,
                    ),
                  ),
                ],
              ),
            ),
            Icon(
              Icons.chevron_right_outlined,
              color: VertexColors.textoSecundario,
            ),
          ],
        ),
      ),
    );
  }
}

class _FiadoDaLoja extends ConsumerWidget {
  const _FiadoDaLoja({required this.recebidoHoje, required this.aoTocar});

  final double? recebidoHoje;
  final VoidCallback aoTocar;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final analisesAsync = ref.watch(analisesClientesProvider);
    final movimentos = ref.watch(movimentosFiadoProvider).valueOrNull;

    final agora = DateTime.now();
    final recebidoMes = movimentos
        ?.where(
          (m) =>
              m.tipo == 'PAGAMENTO' &&
              m.data.year == agora.year &&
              m.data.month == agora.month,
        )
        .fold<double>(0, (s, m) => s + m.valor);

    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 24, 16, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const TituloSecao('Fiado da loja'),
          analisesAsync.when(
            loading: () => const SkeletonBox(height: 120, borderRadius: 16),
            error: (erro, _) => const SizedBox.shrink(),
            data: (analises) {
              final devendo = analises.values.where((a) => a.devendo).toList();
              final total = devendo.fold<double>(
                0,
                (s, a) => s + a.saldoDevedor,
              );
              final inad = devendo.where((a) => a.inadimplente).length;
              final atraso = devendo
                  .where((a) => a.status == StatusCliente.pagaComAtraso)
                  .length;
              final emDia = devendo.length - inad - atraso;

              final partes = [
                (emDia, VertexColors.sucesso, 'Em dia'),
                (atraso, VertexColors.alerta, 'Pagam com atraso'),
                (inad, VertexColors.erro, 'Há muito tempo em aberto'),
              ];

              return Card(
                clipBehavior: Clip.antiAlias,
                child: InkWell(
                  onTap: aoTocar,
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Em aberto · ${devendo.length} clientes',
                                    style: TextStyle(
                                      fontSize: 13,
                                      color: VertexColors.textoSecundario,
                                    ),
                                  ),
                                  FittedBox(
                                    fit: BoxFit.scaleDown,
                                    alignment: Alignment.centerLeft,
                                    child: Text(
                                      moedaTela(total),
                                      style: TextStyle(
                                        fontFamily: VertexTheme.fonteDisplay,
                                        fontSize: 24,
                                        fontWeight: FontWeight.w700,
                                        color: VertexColors.texto,
                                        fontFeatures: tabular,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            if (recebidoMes != null)
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.end,
                                children: [
                                  Text(
                                    'Recebido no mês',
                                    style: TextStyle(
                                      fontSize: 13,
                                      color: VertexColors.textoSecundario,
                                    ),
                                  ),
                                  Text(
                                    moedaTela(recebidoMes),
                                    style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w700,
                                      color: VertexColors.sucesso,
                                      fontFeatures: tabular,
                                    ),
                                  ),
                                ],
                              ),
                          ],
                        ),
                        if (devendo.isNotEmpty) ...[
                          const SizedBox(height: 16),
                          ClipRRect(
                            borderRadius: BorderRadius.circular(6),
                            child: SizedBox(
                              height: 10,
                              child: Row(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  for (final (qtd, cor, _) in partes)
                                    if (qtd > 0)
                                      Expanded(
                                        flex: qtd,
                                        child: Padding(
                                          padding: const EdgeInsets.only(
                                            right: 2,
                                          ),
                                          child: ColoredBox(color: cor),
                                        ),
                                      ),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 14,
                            runSpacing: 6,
                            children: [
                              for (final (qtd, cor, rotulo) in partes)
                                Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Container(
                                      width: 8,
                                      height: 8,
                                      decoration: BoxDecoration(
                                        color: cor,
                                        borderRadius: BorderRadius.circular(2),
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      '$rotulo · $qtd',
                                      style: TextStyle(
                                        fontSize: 12.5,
                                        color: VertexColors.textoSecundario,
                                      ),
                                    ),
                                  ],
                                ),
                            ],
                          ),
                        ],
                        if (recebidoHoje != null && recebidoHoje! > 0) ...[
                          const SizedBox(height: 8),
                          Text(
                            'Hoje entraram ${moedaTela(recebidoHoje!)} de fiado.',
                            style: TextStyle(
                              fontSize: 12.5,
                              color: VertexColors.textoSecundario,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              );
            },
          ),
          const SizedBox(height: 8),
        ],
      ),
    );
  }
}
