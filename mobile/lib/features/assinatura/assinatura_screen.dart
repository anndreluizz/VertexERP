import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api_client.dart';
import '../../core/providers.dart';
import '../../models/assinatura.dart';
import '../../theme/avisos.dart';
import '../../theme/componentes.dart';
import '../../theme/lista_agrupada.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import 'assinar_sheet.dart';
import 'assinatura_provider.dart';

/// Mensalidade do Vertex: ver a situação, escolher o plano e pagar. Só o
/// administrador chega aqui (o servidor também barra).
class AssinaturaScreen extends ConsumerStatefulWidget {
  const AssinaturaScreen({super.key});

  @override
  ConsumerState<AssinaturaScreen> createState() => _AssinaturaScreenState();
}

class _AssinaturaScreenState extends ConsumerState<AssinaturaScreen>
    with WidgetsBindingObserver {
  static const _espera = Duration(seconds: 5);
  static const _maxConsultas = 360; // 30 min; depois, "Já paguei"

  Assinatura? _nova; // mais recente que a do provider
  Uri? _fatura;
  Assinatura? _antesDePagar;
  Timer? _timer;
  int _consultas = 0;
  bool _consultando = false;
  bool _ocupado = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // voltou do banco ou do navegador: confere na hora
    if (state == AppLifecycleState.resumed && _fatura != null) _conferir();
  }

  void _pararEspera() {
    _timer?.cancel();
    _timer = null;
    _fatura = null;
    _antesDePagar = null;
  }

  Future<void> _conferir() async {
    final antes = _antesDePagar;
    if (_consultando || _ocupado || antes == null) return;
    if (++_consultas >= _maxConsultas) _timer?.cancel();
    _consultando = true;
    try {
      final a = await ref.read(assinaturaActionsProvider).verificar();
      // trocou ou cancelou enquanto a resposta vinha: ela não vale mais
      if (!mounted || !identical(antes, _antesDePagar)) return;
      setState(() => _nova = a);
      if (a.pagouDepoisDe(antes)) _confirmarPagamento(a);
    } catch (_) {
      // sem internet por um instante: tenta de novo na próxima
    } finally {
      _consultando = false;
    }
  }

  void _confirmarPagamento(Assinatura a) {
    setState(_pararEspera);
    showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        icon: Icon(
          Icons.check_circle_outline,
          size: 40,
          color: VertexColors.sucesso,
        ),
        title: const Text('Pagamento confirmado'),
        content: Text('Pago até ${a.vence}. Obrigado por usar o Vertex!'),
        actions: [
          FilledButton(
            onPressed: () => Navigator.pop(c),
            child: const Text('Continuar'),
          ),
        ],
      ),
    );
  }

  Future<void> _abrirFatura(Uri url) async {
    var abriu = false;
    try {
      abriu = await launchUrl(url, mode: LaunchMode.externalApplication);
    } catch (_) {
      // sem navegador: o aviso abaixo explica
    }
    if (!abriu && mounted) {
      toast(context, 'A fatura não abriu. Toque em "Abrir a fatura".');
    }
  }

  Future<void> _fazer(Future<void> Function() acao) async {
    if (_ocupado) return;
    setState(() => _ocupado = true);
    try {
      await acao();
    } catch (e) {
      if (mounted) {
        toast(
          context,
          mensagemDeErro(e, fallback: 'Não foi possível concluir.'),
        );
      }
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _escolher(Assinatura atual, Plano p, PrecosPlanos precos) =>
      _fazer(() async {
        final acoes = ref.read(assinaturaActionsProvider);
        if (atual.ehTroca(p)) {
          final ok = await confirmarModal(
            context,
            titulo: 'Trocar para o plano ${p.nome.toLowerCase()}?',
            texto:
                '${precos.preco(p)}. Você não paga nada agora: o plano novo '
                'começa depois de ${atual.vence}.',
            rotuloConfirmar: 'Trocar de plano',
          );
          if (!ok) return;
          final a = await acoes.trocar(p);
          if (!mounted) return;
          setState(() {
            _pararEspera(); // a fatura que estava aberta deixou de valer
            _nova = a;
          });
          toast(context, 'Plano trocado.');
          return;
        }

        final loja = await acoes.dadosDaLoja();
        if (!mounted) return;
        final url = await abrirAssinar(
          context,
          plano: p,
          precos: precos,
          nome: loja.nome,
          documento: loja.documento,
          email: ref.read(sessaoControllerProvider).usuario?.email ?? '',
        );
        if (url == null || !mounted) return;
        setState(() {
          _fatura = url;
          _antesDePagar = atual;
          _consultas = 0;
          _timer?.cancel();
          _timer = Timer.periodic(_espera, (_) => _conferir());
        });
        await _abrirFatura(url);
      });

  Future<void> _jaPaguei(Assinatura atual) => _fazer(() async {
    final a = await ref.read(assinaturaActionsProvider).verificar();
    if (!mounted) return;
    setState(() => _nova = a);
    if (a.pagouDepoisDe(_antesDePagar ?? atual)) {
      _confirmarPagamento(a);
    } else {
      toast(
        context,
        'O pagamento ainda não apareceu. Boleto demora mais que Pix para cair.',
      );
    }
  });

  Future<void> _cancelar(Assinatura atual) => _fazer(() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Cancelar a assinatura?'),
        content: Text(
          '${atual.emDia || atual.situacao == 'TESTE' ? 'Você usa tudo normalmente até ${atual.vence}. Depois disso' : 'A fatura em aberto é cancelada. Sem outro plano'}, '
          'as vendas novas ficam bloqueadas. Seus dados continuam guardados.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Manter'),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: VertexColors.erro),
            onPressed: () => Navigator.pop(c, true),
            child: const Text('Cancelar assinatura'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    final a = await ref.read(assinaturaActionsProvider).cancelar();
    if (!mounted) return;
    setState(() {
      _pararEspera();
      _nova = a;
    });
    toast(context, 'Assinatura cancelada. Você não será mais cobrado.');
  });

  Future<void> _recarregar() async {
    setState(() => _nova = null);
    ref.invalidate(precosProvider);
    try {
      ref.invalidate(assinaturaProvider);
      await ref.read(assinaturaProvider.future);
    } catch (_) {
      // a tela já mostra o erro
    }
  }

  @override
  Widget build(BuildContext context) {
    final carregada = ref.watch(assinaturaProvider);
    final precos = ref.watch(precosProvider);
    final atual = _nova ?? carregada.valueOrNull;

    return Scaffold(
      appBar: AppBar(title: const Text('Assinatura do Vertex')),
      body: RefreshIndicator(
        onRefresh: _recarregar,
        child: atual == null
            ? carregada.isLoading
                  ? const SkeletonList()
                  : _falha(carregada.error!)
            : ListView(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                children: [
                  _CartaoSituacao(atual),
                  if (_fatura != null) _aguardando(atual),
                  if (atual.temMensalidade) ..._planos(atual, precos),
                ],
              ),
      ),
    );
  }

  Widget _falha(Object erro) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      const SizedBox(height: 56),
      Text(
        mensagemDeErro(erro, fallback: 'Não foi possível ver a assinatura.'),
        textAlign: TextAlign.center,
      ),
      const SizedBox(height: 16),
      OutlinedButton(
        onPressed: _recarregar,
        child: const Text('Tentar de novo'),
      ),
    ],
  );

  Widget _aguardando(Assinatura atual) {
    final tema = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: ListaAgrupada(
        linhas: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Aguardando o pagamento', style: tema.titleMedium),
                const SizedBox(height: 4),
                Text(
                  'Quando ele cair, o Vertex libera sozinho no celular e no '
                  'computador. Pix costuma levar poucos minutos; boleto, até '
                  '3 dias úteis.',
                  style: tema.bodySmall,
                ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _ocupado ? null : () => _abrirFatura(_fatura!),
                  child: const Text('Abrir a fatura'),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: _ocupado ? null : () => _jaPaguei(atual),
                  child: const Text('Já paguei'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  List<Widget> _planos(Assinatura atual, AsyncValue<PrecosPlanos> precos) {
    final tema = Theme.of(context).textTheme;
    final p = precos.valueOrNull;
    return [
      const CabecalhoGrupo('Planos'),
      if (p != null)
        ListaAgrupada(
          linhas: [
            for (final plano in p.planos)
              _LinhaPlano(
                plano: plano,
                precos: p,
                selo: plano == atual.plano
                    ? 'Seu plano'
                    : plano == atual.renova
                    ? 'Próximo plano'
                    : null,
                acao: atual.acao(plano),
                aoTocar: _ocupado ? null : () => _escolher(atual, plano, p),
              ),
          ],
        )
      else if (precos.isLoading)
        const Padding(
          padding: EdgeInsets.all(24),
          child: Center(child: CircularProgressIndicator()),
        )
      else ...[
        Text(
          mensagemDeErro(
            precos.error!,
            fallback: 'Não foi possível ver os planos.',
          ),
        ),
        const SizedBox(height: 12),
        OutlinedButton(
          onPressed: () => ref.invalidate(precosProvider),
          child: const Text('Tentar de novo'),
        ),
      ],
      const SizedBox(height: 16),
      Text(
        'Você paga na página segura do Asaas. O Vertex não vê os dados do seu '
        'cartão.',
        style: tema.bodySmall,
      ),
      if (_fatura == null && !atual.emDia) ...[
        const SizedBox(height: 8),
        TextButton(
          onPressed: _ocupado ? null : () => _jaPaguei(atual),
          child: const Text('Já paguei'),
        ),
      ],
      if (atual.renova != null) ...[
        const SizedBox(height: 8),
        TextButton(
          style: TextButton.styleFrom(foregroundColor: VertexColors.erro),
          onPressed: _ocupado ? null : () => _cancelar(atual),
          child: const Text('Cancelar assinatura'),
        ),
      ],
    ];
  }
}

class _CartaoSituacao extends StatelessWidget {
  const _CartaoSituacao(this.assinatura);

  final Assinatura assinatura;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final r = assinatura.resumo();
    final (fundo, cor) = switch (r.tom) {
      Tom.bom => (VertexColors.sucessoClaro, VertexColors.sucesso),
      Tom.neutro => (
        VertexColors.primariaClara,
        VertexColors.escuro ? VertexColors.texto : VertexColors.primaria,
      ),
      Tom.atencao => (VertexColors.alertaClaro, VertexColors.alertaTexto),
      Tom.ruim => (VertexColors.erroClaro, VertexColors.erro),
    };
    return ListaAgrupada(
      linhas: [
        Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Selo(r.selo, fundo: fundo, cor: cor),
              const SizedBox(height: 12),
              Text(r.titulo, style: tema.titleLarge),
              if (r.detalhe.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(r.detalhe, style: tema.bodyMedium),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _LinhaPlano extends StatelessWidget {
  const _LinhaPlano({
    required this.plano,
    required this.precos,
    required this.selo,
    required this.acao,
    required this.aoTocar,
  });

  final Plano plano;
  final PrecosPlanos precos;
  final String? selo;
  final String? acao;
  final VoidCallback? aoTocar;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Text(plano.nome, style: tema.titleSmall)),
              if (selo != null)
                Selo(
                  selo!,
                  fundo: VertexColors.primariaClara,
                  cor: VertexColors.escuro
                      ? VertexColors.texto
                      : VertexColors.primaria,
                ),
            ],
          ),
          const SizedBox(height: 4),
          Text(precos.preco(plano), style: tema.titleLarge),
          const SizedBox(height: 4),
          Text(precos.detalhe(plano), style: tema.bodySmall),
          if (acao != null) ...[
            const SizedBox(height: 12),
            if (acao == 'Pagar agora')
              FilledButton(onPressed: aoTocar, child: Text(acao!))
            else
              OutlinedButton(onPressed: aoTocar, child: Text(acao!)),
          ],
        ],
      ),
    );
  }
}
