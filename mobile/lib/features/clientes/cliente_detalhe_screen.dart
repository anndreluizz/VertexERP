import 'package:flutter/material.dart';
import '../../theme/avisos.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/cliente_analise.dart';
import '../../core/providers.dart';
import '../../core/formatadores.dart';
import '../../core/valor_digitado.dart';
import '../../core/mensagem_lembrete.dart';
import '../../core/privacidade.dart';
import '../../models/cliente.dart';
import '../../models/movimento_fiado.dart';
import '../../theme/componentes.dart';
import '../../theme/lista_agrupada.dart';
import '../../theme/skeleton.dart';
import '../../theme/vertex_colors.dart';
import '../../theme/vertex_theme.dart';
import '../vender/venda_logica.dart' show Forma;
import 'clientes_provider.dart';

class ClienteDetalheScreen extends ConsumerWidget {
  const ClienteDetalheScreen({super.key, required this.clienteId});

  final int clienteId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final clienteAsync = ref.watch(clienteProvider(clienteId));

    return clienteAsync.when(
      loading: () => Scaffold(appBar: AppBar(), body: const SkeletonList()),
      error: (erro, _) => Scaffold(
        appBar: AppBar(),
        body: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Não foi possível carregar o cliente. Puxe a tela para baixo para tentar de novo.',
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: () => ref.invalidate(clienteProvider(clienteId)),
                icon: const Icon(Icons.refresh_outlined, size: 18),
                label: const Text('Tentar de novo'),
              ),
            ],
          ),
        ),
      ),
      data: (cliente) => _Ficha(cliente: cliente),
    );
  }
}

class _Ficha extends ConsumerWidget {
  const _Ficha({required this.cliente});

  final Cliente cliente;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final usuario = ref.watch(sessaoControllerProvider).usuario;
    // negativado não compra: o servidor recusa
    final podeAnotar = !cliente.negativado && (usuario?.podeVender ?? true);
    final podeReceber = usuario?.podeReceberFiado ?? true;
    final saldoAsync = ref.watch(saldoFiadoProvider(cliente.id));
    final historicoAsync = ref.watch(historicoFiadoProvider(cliente.id));
    final analise = historicoAsync.hasValue
        ? analisarCliente(historicoAsync.value!)
        : null;
    final saldo = saldoAsync.valueOrNull ?? analise?.saldoDevedor;
    final (fundoStatus, corStatus, _) = coresStatusCliente(
      analise?.status ?? StatusCliente.quitado,
    );

    return Scaffold(
      appBar: AppBar(
        actions: [
          if (cliente.telefone != null)
            IconButton(
              tooltip: 'Ligar',
              icon: const Icon(Icons.call_outlined),
              onPressed: () => launchUrl(
                Uri.parse(
                  'tel:${cliente.telefone!.replaceAll(RegExp(r'[^0-9+]'), '')}',
                ),
              ),
            ),
          const SizedBox(width: 8),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Container(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
          decoration: BoxDecoration(
            color: VertexColors.card,
            border: Border(top: BorderSide(color: VertexColors.borda)),
          ),
          child: Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(64, 52),
                  ),
                  onPressed: podeAnotar
                      ? () => _abrirAnotar(context, ref)
                      : null,
                  icon: const Icon(Icons.edit_note_outlined, size: 22),
                  label: const Text('Anotar'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(child: _botaoMenuWhatsapp(context, ref)),
              const SizedBox(width: 8),
              Expanded(
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(64, 52),
                  ),
                  onPressed: podeReceber
                      ? () => _abrirReceber(context, ref, saldo ?? 0)
                      : null,
                  icon: const Icon(Icons.payments_outlined, size: 20),
                  label: const Text('Receber'),
                ),
              ),
            ],
          ),
        ),
      ),
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(saldoFiadoProvider(cliente.id));
          ref.invalidate(historicoFiadoProvider(cliente.id));
          await ref.read(historicoFiadoProvider(cliente.id).future);
        },
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
          children: [
            _Cabecalho(cliente: cliente, fundo: fundoStatus, cor: corStatus),
            const SizedBox(height: 16),
            saldoAsync.isLoading && analise == null
                ? const SkeletonBox(height: 132, borderRadius: 20)
                : _PainelSaldo(
                    saldo: saldo,
                    limite: cliente.limiteCredito,
                    dias: analise?.diasEmAtraso,
                  ),
            const SizedBox(height: 16),
            if (analise != null) _Indicadores(analise: analise),
            const SizedBox(height: 24),
            const TituloSecao('Histórico'),
            historicoAsync.when(
              loading: () => const SkeletonListCard(),
              error: (erro, _) => const Padding(
                padding: EdgeInsets.all(16),
                child: Text(
                  'Não foi possível carregar o histórico. Puxe a tela para baixo para tentar de novo.',
                ),
              ),
              data: (movimentos) {
                if (movimentos.isEmpty) {
                  return Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(
                      'Nenhuma movimentação registrada.',
                      style: TextStyle(color: VertexColors.textoSecundario),
                    ),
                  );
                }

                return ListaAgrupada(
                  recuo: 62,
                  linhas: [
                    for (final movimento in movimentos)
                      // lançamento de venda só se corrige pela venda
                      if (movimento.vendaId == null &&
                          (ref
                                  .watch(sessaoControllerProvider)
                                  .usuario
                                  ?.podeCorrigirFiado ??
                              false))
                        InkWell(
                          onLongPress: () =>
                              _corrigirMovimento(context, ref, movimento),
                          child: _linhaMovimento(context, movimento),
                        )
                      else
                        _linhaMovimento(context, movimento),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _abrirAnotar(BuildContext context, WidgetRef ref) async {
    final r = await showModalBottomSheet<(double, String)>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _AnotarSheet(nome: cliente.nome),
    );
    if (r == null || !context.mounted) return;
    final erro = await ref
        .read(clientesActionsProvider)
        .anotar(cliente.id, r.$1, descricao: r.$2.isEmpty ? null : r.$2);
    if (!context.mounted) return;
    _mostrarSnack(
      context,
      erro ?? 'Anotado no caderno: ${formatarMoeda(r.$1)}.',
    );
  }

  /// "Cobrar" abre o menu com as mesmas mensagens do Desktop (extrato,
  /// cobranca, saldo, haver, cadastro) -- todas via texto livre, mesmo
  /// endpoint POST /clientes/{id}/whatsapp.
  Widget _botaoMenuWhatsapp(BuildContext context, WidgetRef ref) {
    final temTelefone = cliente.telefone != null;

    return PopupMenuButton<_AcaoWhatsapp>(
      tooltip: temTelefone ? 'Mensagens pelo WhatsApp' : 'Cliente sem telefone',
      enabled: temTelefone,
      position: PopupMenuPosition.over,
      onSelected: (acao) => _executarAcaoWhatsapp(context, ref, acao),
      itemBuilder: (context) => const [
        PopupMenuItem(
          value: _AcaoWhatsapp.cobranca,
          child: Text('Enviar lembrete'),
        ),
        PopupMenuItem(
          value: _AcaoWhatsapp.saldo,
          child: Text('Enviar saldo em aberto'),
        ),
        PopupMenuItem(
          value: _AcaoWhatsapp.extrato,
          child: Text('Enviar extrato completo'),
        ),
        PopupMenuItem(value: _AcaoWhatsapp.haver, child: Text('Enviar haver')),
        PopupMenuItem(
          value: _AcaoWhatsapp.agradecerPagamento,
          child: Text('Agradecer pagamento'),
        ),
        PopupMenuItem(
          value: _AcaoWhatsapp.agradecerCompra,
          child: Text('Agradecer compra'),
        ),
        PopupMenuItem(
          value: _AcaoWhatsapp.cadastro,
          child: Text('Enviar cadastro do cliente'),
        ),
      ],
      child: IgnorePointer(
        child: OutlinedButton.icon(
          style: OutlinedButton.styleFrom(minimumSize: const Size(64, 52)),
          onPressed: temTelefone ? () {} : null,
          icon: Icon(
            Icons.chat_outlined,
            size: 20,
            color: temTelefone ? const Color(0xFF25D366) : null,
          ),
          label: const Text('WhatsApp'),
        ),
      ),
    );
  }

  Future<void> _executarAcaoWhatsapp(
    BuildContext context,
    WidgetRef ref,
    _AcaoWhatsapp acao,
  ) async {
    final saldo = await ref.read(saldoFiadoProvider(cliente.id).future);
    final historico = await ref.read(historicoFiadoProvider(cliente.id).future);

    if (!context.mounted) return;

    // historicoFiadoProvider ordena mais-novo primeiro; pra somar saldo
    // corrido (igual o Desktop) precisamos da ordem cronologica.
    final cronologico = [...historico]
      ..sort((a, b) => a.data.compareTo(b.data));

    String texto;

    switch (acao) {
      case _AcaoWhatsapp.extrato:
        texto = _textoExtrato(saldo, cronologico);
        break;
      case _AcaoWhatsapp.cobranca:
        if (saldo <= 0) {
          _mostrarSnack(context, 'Este cliente não tem saldo em aberto.');
          return;
        }
        final loja = ref.read(sessaoControllerProvider).nomeLoja ?? '';
        texto = _textoCobranca(saldo, await MensagemLembrete.ler(), loja);
        break;
      case _AcaoWhatsapp.saldo:
        texto = _textoSaldoDevedor(saldo);
        break;
      case _AcaoWhatsapp.haver:
        final haveres = cronologico.where((m) => m.tipo == 'HAVER').toList();
        if (haveres.isEmpty) {
          _mostrarSnack(
            context,
            'Este cliente ainda não tem nenhum crédito (Haver) lançado.',
          );
          return;
        }
        texto = _textoHaver(haveres.last, cronologico);
        break;
      case _AcaoWhatsapp.cadastro:
        texto = _textoCadastro(saldo);
        break;
      case _AcaoWhatsapp.agradecerCompra:
        texto = _textoAgradecimento(ref);
        break;
      case _AcaoWhatsapp.agradecerPagamento:
        final ultimo = historico
            .where((m) => m.tipo == 'PAGAMENTO')
            .firstOrNull;
        if (ultimo == null) {
          _mostrarSnack(
            context,
            'Este cliente ainda não tem pagamento registrado.',
          );
          return;
        }
        texto = _textoAgradecimento(ref, pagamento: ultimo.valor, saldo: saldo);
        break;
    }

    if (!context.mounted) return;
    await _enviarTexto(context, ref, texto);
  }

  /// Mesmo texto do Desktop (ficha > WhatsApp > Enviar Agradecimento):
  /// pagamento leva valor + saldo restante; compra so' agradece.
  String _textoAgradecimento(
    WidgetRef ref, {
    double? pagamento,
    double? saldo,
  }) {
    final loja = ref.read(sessaoControllerProvider).nomeLoja ?? 'Vertex ERP';
    final partes = ['Olá, ${cliente.nome}! Tudo bem?'];
    if (pagamento == null) {
      partes.add('Muito obrigado pela sua compra!');
    } else {
      partes.add(
        'Muito obrigado pelo seu pagamento de ${formatarMoeda(pagamento)}!',
      );
      partes.add(
        (saldo ?? 0) > 0.009
            ? 'Saldo restante da sua conta: ${formatarMoeda(saldo!)}'
            : 'Sua conta está quitada!',
      );
    }
    partes.add('Agradecemos a preferência!');
    partes.add('Equipe $loja');
    return partes.join('\n\n');
  }

  Future<void> _enviarTexto(
    BuildContext context,
    WidgetRef ref,
    String texto,
  ) async {
    if (!context.mounted) return;

    final enviado = await ref
        .read(clientesActionsProvider)
        .enviarWhatsapp(cliente.id, texto);

    if (!context.mounted) return;

    if (enviado) {
      _mostrarSnack(context, 'Mensagem enviada pelo WhatsApp com sucesso.');
      return;
    }

    // fallback: abre o WhatsApp com a mensagem ja pronta (integracao
    // Z-API desligada ou envio automatico falhou).
    await _abrirWhatsApp(context, cliente.telefone!, texto: texto);
  }

  String _cabecalho(String titulo) => '*$titulo*';

  String _textoExtrato(double saldo, List<MovimentoFiado> cronologico) {
    var saldoCorrido = 0.0;
    final linhas = <String>[];
    var totalComprado = 0.0;
    var totalPago = 0.0;

    for (final mov in cronologico) {
      final compra = mov.tipo == 'COMPRA';
      saldoCorrido += compra ? mov.valor : -mov.valor;

      if (compra) {
        totalComprado += mov.valor;
      } else if (mov.tipo == 'PAGAMENTO') {
        totalPago += mov.valor;
      }

      final rotulo = switch (mov.tipo) {
        'COMPRA' => '🛒 Compra',
        'PAGAMENTO' => '💵 Pagamento',
        'HAVER' => '💰 Haver',
        'PERDA' => '🔒 Perda (baixada)',
        _ => mov.tipo,
      };
      final sinal = compra ? '+' : '-';

      linhas.add(
        '${formatarDataHora(mov.data)} | $rotulo | '
        '${mov.descricao ?? "—"} | $sinal ${formatarMoeda(mov.valor)} | '
        'Saldo: ${formatarMoeda(saldoCorrido)}',
      );
    }

    final movimentacoes = linhas.isEmpty
        ? 'Nenhuma movimentação registrada.'
        : linhas.join('\n');

    return '${_cabecalho('EXTRATO DO CLIENTE')}\n\n'
        'Cliente: ${cliente.nome}\n'
        'Telefone: ${cliente.telefone ?? "—"}\n'
        'Cliente desde: ${formatarData(cliente.criadoEm)}\n'
        'Saldo Atual: ${formatarMoeda(saldo)}\n\n'
        '*MOVIMENTAÇÕES*\n'
        '$movimentacoes\n\n'
        'Total Comprado: ${formatarMoeda(totalComprado)}\n'
        'Total Pago: ${formatarMoeda(totalPago)}\n'
        'Saldo em aberto: ${formatarMoeda(saldo)}\n\n'
        'Muito obrigado pela preferência!';
  }

  String _textoCobranca(double saldo, String modelo, String loja) {
    final corpo = MensagemLembrete.preencher(
      modelo,
      nome: cliente.nome,
      saldo: saldo,
      loja: loja,
    );
    return '${_cabecalho('COBRANÇA')}\n\n$corpo';
  }

  String _textoSaldoDevedor(double saldo) {
    return '${_cabecalho('SALDO DEVEDOR')}\n\n'
        'Olá, ${cliente.nome}!\n'
        'Seu saldo em aberto atual é de ${formatarMoeda(saldo)}.';
  }

  String _textoHaver(MovimentoFiado haver, List<MovimentoFiado> cronologico) {
    var saldoCorrido = 0.0;
    for (final mov in cronologico) {
      final compra = mov.tipo == 'COMPRA';
      saldoCorrido += compra ? mov.valor : -mov.valor;
      if (identical(mov, haver)) break;
    }

    return '${_cabecalho('CRÉDITO (HAVER)')}\n\n'
        'Olá, ${cliente.nome}!\n'
        'Você recebeu um crédito de ${formatarMoeda(haver.valor)} em '
        '${formatarDataHora(haver.data)}.\n'
        'Motivo: ${haver.descricao ?? "—"}\n\n'
        'Seu saldo em aberto atualizado é de ${formatarMoeda(saldoCorrido)}.';
  }

  String _textoCadastro(double saldo) {
    final partes = <String>[
      _cabecalho('CADASTRO DO CLIENTE'),
      '',
      'Nome: ${cliente.nome}',
    ];

    if (cliente.cpfCnpj != null) partes.add('CPF/CNPJ: ${cliente.cpfCnpj}');
    if (cliente.telefone != null) partes.add('Telefone: ${cliente.telefone}');
    if (cliente.email != null) partes.add('E-mail: ${cliente.email}');
    if (cliente.enderecoCompleto.isNotEmpty) {
      partes.add('Endereço: ${cliente.enderecoCompleto}');
    }

    partes.add('Cliente desde: ${formatarData(cliente.criadoEm)}');
    partes.add('Saldo Atual: ${formatarMoeda(saldo)}');
    partes.add('');
    partes.add('Muito obrigado pela preferência!');

    return partes.join('\n');
  }

  void _mostrarSnack(BuildContext context, String mensagem) {
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(mensagem)));
  }

  Future<void> _abrirWhatsApp(
    BuildContext context,
    String telefone, {
    String? texto,
  }) async {
    final numero = telefone.replaceAll(RegExp(r'[^0-9]'), '');
    final query = texto != null ? '?text=${Uri.encodeComponent(texto)}' : '';
    final uri = Uri.parse('https://wa.me/55$numero$query');

    final abriu = await launchUrl(uri, mode: LaunchMode.externalApplication);

    if (!abriu && context.mounted) {
      toast(context, 'Não foi possível abrir o WhatsApp.');
    }
  }

  Future<void> _abrirReceber(
    BuildContext context,
    WidgetRef ref,
    double saldo,
  ) async {
    final recebido = await showModalBottomSheet<(double, Forma)>(
      context: context,
      isScrollControlled: true,
      builder: (context) => _ReceberSheet(nome: cliente.nome, saldo: saldo),
    );

    if (recebido == null || recebido.$1 <= 0 || !context.mounted) return;
    final (valor, forma) = recebido;

    final erro = await ref
        .read(clientesActionsProvider)
        .receberPagamento(cliente.id, valor, forma: forma.codigo);

    if (!context.mounted) return;

    toast(
      context,
      erro ??
          'Recebimento de ${formatarMoeda(valor)} '
              '(${forma.rotulo}) registrado.',
    );
  }

  /// Segurar a linha: corrigir o valor ou excluir o lançamento.
  Future<void> _corrigirMovimento(
    BuildContext context,
    WidgetRef ref,
    MovimentoFiado movimento,
  ) async {
    final acao = await showModalBottomSheet<String>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.edit_outlined),
              title: const Text('Corrigir valor'),
              onTap: () => Navigator.pop(context, 'corrigir'),
            ),
            ListTile(
              leading: Icon(
                Icons.delete_outline_outlined,
                color: VertexColors.erro,
              ),
              title: const Text('Excluir lançamento'),
              onTap: () => Navigator.pop(context, 'excluir'),
            ),
          ],
        ),
      ),
    );
    if (acao == null || !context.mounted) return;

    double? novoValor;
    if (acao == 'corrigir') {
      novoValor = await showDialog<double>(
        context: context,
        builder: (context) => _CorrigirValorDialog(inicial: movimento.valor),
      );
      if (novoValor == null) return;
    } else {
      if (!context.mounted) return;
      final ok = await confirmarModal(
        context,
        titulo: 'Excluir lançamento?',
        texto:
            '${formatarMoeda(movimento.valor)} em '
            '${formatarDataHora(movimento.data)} será apagado.',
        rotuloConfirmar: 'Excluir',
      );
      if (!ok) return;
    }

    if (!context.mounted) return;
    final acoes = ref.read(clientesActionsProvider);
    final mensageiro = ScaffoldMessenger.of(context);

    // Excluir: espera uns segundos antes de apagar de verdade -- "Desfazer"
    // cancela e nada acontece no servidor.
    if (novoValor == null) {
      final fechou = await mensageiro
          .showSnackBar(
            SnackBar(
              content: const Text('Lançamento excluído.'),
              duration: const Duration(seconds: 5),
              action: SnackBarAction(label: 'Desfazer', onPressed: () {}),
            ),
          )
          .closed;
      if (fechou == SnackBarClosedReason.action) return;
    }

    final erro = await acoes.corrigirMovimento(
      cliente.id,
      movimento.id,
      valor: novoValor,
    );
    if (erro != null) {
      mensageiro.showSnackBar(SnackBar(content: Text(erro)));
    } else if (novoValor != null) {
      // Corrigir: "Desfazer" volta o valor antigo
      mensageiro.showSnackBar(
        SnackBar(
          content: const Text('Valor corrigido.'),
          duration: const Duration(seconds: 6),
          action: SnackBarAction(
            label: 'Desfazer',
            onPressed: () => acoes.corrigirMovimento(
              cliente.id,
              movimento.id,
              valor: movimento.valor,
            ),
          ),
        ),
      );
    }
  }

  Widget _linhaMovimento(BuildContext context, MovimentoFiado movimento) {
    final compra = movimento.tipo == 'COMPRA';
    final saldoAnterior =
        compra && (movimento.descricao ?? '').toLowerCase() == 'saldo anterior';

    final IconData icone;
    final Color fundo;
    final Color cor;
    final String titulo;

    if (saldoAnterior) {
      icone = Icons.menu_book_outlined;
      fundo = VertexColors.primariaClara;
      cor = VertexColors.escuro ? VertexColors.texto : VertexColors.primaria;
      titulo = 'Saldo anterior';
    } else if (compra) {
      icone = Icons.shopping_cart_outlined;
      fundo = VertexColors.fundo;
      cor = VertexColors.texto;
      titulo = movimento.vendaId != null
          ? 'Compra · Venda #${movimento.vendaId}'
          : (movimento.descricao ?? 'Compra a prazo');
    } else if (movimento.tipo == 'HAVER') {
      icone = Icons.savings_outlined;
      fundo = VertexColors.alertaClaro;
      cor = VertexColors.alertaTexto;
      titulo = movimento.descricao ?? 'Crédito (haver)';
    } else if (movimento.tipo == 'PERDA') {
      icone = Icons.lock_outlined;
      fundo = VertexColors.erroClaro;
      cor = VertexColors.erro;
      titulo = movimento.descricao ?? 'Dívida baixada como perda';
    } else {
      icone = Icons.check_outlined;
      fundo = VertexColors.sucessoClaro;
      cor = VertexColors.sucesso;
      final forma = formatarFormaPagamento(movimento.formaPagamento);
      titulo = forma.isEmpty ? 'Pagamento' : 'Pagamento · $forma';
    }

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 44,
            decoration: BoxDecoration(
              color: fundo,
              borderRadius: BorderRadius.circular(16),
            ),
            child: Icon(icone, size: 18, color: cor),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  titulo,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  formatarQuando(movimento.data),
                  style: TextStyle(
                    fontSize: 12.5,
                    color: VertexColors.textoSecundario,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Text(
            '${compra ? '+' : '−'} ${moedaTela(movimento.valor)}',
            style: TextStyle(
              fontSize: 14.5,
              fontWeight: FontWeight.w700,
              fontFeatures: tabular,
              color: compra ? VertexColors.texto : VertexColors.sucesso,
            ),
          ),
        ],
      ),
    );
  }
}

enum _AcaoWhatsapp {
  extrato,
  cobranca,
  saldo,
  haver,
  cadastro,
  agradecerPagamento,
  agradecerCompra,
}

class _Cabecalho extends StatelessWidget {
  const _Cabecalho({
    required this.cliente,
    required this.fundo,
    required this.cor,
  });

  final Cliente cliente;
  final Color fundo;
  final Color cor;

  @override
  Widget build(BuildContext context) {
    final detalhe = [
      cliente.telefone ?? '',
      'cliente desde ${cliente.criadoEm.year}',
    ].where((p) => p.isNotEmpty).join(' · ');

    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 0, 4, 0),
      child: Row(
        children: [
          AvatarIniciais(
            nome: cliente.nome,
            fundo: fundo,
            cor: cor,
            tamanho: 60,
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  cliente.nome,
                  style: TextStyle(
                    fontFamily: VertexTheme.fonteDisplay,
                    fontSize: 24,
                    fontWeight: FontWeight.w700,
                    height: 1.15,
                    color: VertexColors.texto,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  detalhe,
                  style: TextStyle(
                    fontSize: 13.5,
                    color: VertexColors.textoSecundario,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Saldo devedor em destaque + quanto do limite ja foi usado -- a
/// pergunta que o dono faz ao abrir a ficha ("quanto ele me deve, e
/// ainda pode comprar fiado?").
class _PainelSaldo extends StatelessWidget {
  const _PainelSaldo({required this.saldo, required this.limite, this.dias});

  final double? saldo;
  final double? limite;

  /// Há quantos dias o saldo está no caderno (tom neutro, sem alarme).
  final int? dias;

  @override
  Widget build(BuildContext context) {
    final valor = saldo ?? 0;
    final temLimite = limite != null && limite! > 0;
    final uso = temLimite ? valor / limite! : 0.0;
    final estourou = temLimite && valor > limite!;
    final corBarra = estourou
        ? VertexColors.erro
        : uso > 0.8
        ? VertexColors.alerta
        : VertexColors.primaria;
    final etiqueta = valor <= 0
        ? 'Nada no caderno'
        : (dias == null || dias! <= 0)
        ? 'anotado hoje'
        : 'há $dias ${dias == 1 ? 'dia' : 'dias'} no caderno';

    return Container(
      decoration: BoxDecoration(
        color: VertexColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: VertexColors.borda),
      ),
      clipBehavior: Clip.antiAlias,
      child: CustomPaint(
        painter: _PautaCaderno(VertexColors.primaria.withValues(alpha: 0.10)),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(48, 16, 16, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'No caderno',
                style: TextStyle(
                  fontFamily: VertexTheme.fonteDisplay,
                  fontSize: 18,
                  color: VertexColors.textoSecundario,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                saldo == null ? '—' : moedaTela(valor),
                style: TextStyle(
                  fontFamily: VertexTheme.fonteDisplay,
                  fontSize: 42,
                  fontWeight: FontWeight.w700,
                  height: 1.05,
                  color: VertexColors.primaria,
                  fontFeatures: tabular,
                ),
              ),
              Container(
                height: 3,
                width: 120,
                margin: const EdgeInsets.only(top: 2, bottom: 8),
                decoration: BoxDecoration(
                  color: VertexColors.primaria.withValues(alpha: 0.35),
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              Text(
                etiqueta,
                style: TextStyle(
                  fontSize: 13.5,
                  color: VertexColors.textoSecundario,
                ),
              ),
              if (temLimite) ...[
                const SizedBox(height: 16),
                BarraProgresso(fracao: uso, cor: corBarra, altura: 8),
                const SizedBox(height: 8),
                Text(
                  estourou
                      ? 'Acima do limite de ${moedaTela(limite!)}!'
                      : '${(uso * 100).round()}% do limite de '
                            '${moedaTela(limite!)}',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: estourou
                        ? VertexColors.erro
                        : VertexColors.textoSecundario,
                    fontWeight: estourou ? FontWeight.w700 : null,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Folha pautada com margem à esquerda (azul clara, igual ao protótipo).
class _PautaCaderno extends CustomPainter {
  _PautaCaderno(this.cor);

  final Color cor;

  @override
  void paint(Canvas canvas, Size size) {
    final linha = Paint()
      ..color = cor
      ..strokeWidth = 1;
    for (double y = 28; y < size.height; y += 28) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), linha);
    }
    canvas.drawLine(
      const Offset(32, 0),
      Offset(32, size.height),
      Paint()
        ..color = cor.withValues(alpha: 0.35)
        ..strokeWidth = 1.5,
    );
  }

  @override
  bool shouldRepaint(_PautaCaderno antigo) => antigo.cor != cor;
}

/// Cores legiveis sobre o cartao azul-marinho do saldo (as do tema sao
/// pensadas pra fundo claro).
class VertexPaletaEscuraSobreAzul {
  static const ok = Color(0xFF3FBFA0);
  static const alerta = Color(0xFFD69A3E);
  static const erro = Color(0xFFFF8A80);
}

class _Indicadores extends StatelessWidget {
  const _Indicadores({required this.analise});

  final AnaliseCliente analise;

  @override
  Widget build(BuildContext context) {
    final atraso = analise.diasEmAtraso;
    final ultPag = analise.diasDesdeUltimoPagamento;
    final corAtraso = analise.inadimplente
        ? VertexColors.erro
        : (atraso ?? 0) > prazoBomPagadorDias
        ? VertexColors.alertaTexto
        : VertexColors.texto;

    String dias(int? n) => n == null ? '—' : (n == 1 ? '1 dia' : '$n dias');

    return Row(
      children: [
        Expanded(
          child: _Indicador(
            rotulo: 'Compra mais antiga em aberto',
            valor: dias(atraso),
            cor: corAtraso,
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _Indicador(
            rotulo: 'Último pagamento',
            valor: ultPag == null
                ? 'Nunca pagou'
                : ultPag == 0
                ? 'Pagou hoje'
                : 'Pagou há ${dias(ultPag)}',
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _Indicador(
            rotulo: 'Total comprado no fiado',
            valor: moedaTela(analise.totalComprado),
          ),
        ),
      ],
    );
  }
}

class _Indicador extends StatelessWidget {
  const _Indicador({required this.rotulo, required this.valor, this.cor});

  final String rotulo;
  final String valor;
  final Color? cor;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(8, 16, 8, 16),
      decoration: BoxDecoration(
        color: VertexColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: VertexColors.borda),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            height: 30,
            child: Text(
              rotulo,
              maxLines: 2,
              style: TextStyle(
                fontSize: 11.5,
                height: 1.3,
                color: VertexColors.textoSecundario,
              ),
            ),
          ),
          const SizedBox(height: 4),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              valor,
              style: TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.w700,
                fontFeatures: tabular,
                color: cor ?? VertexColors.texto,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _CorrigirValorDialog extends StatefulWidget {
  const _CorrigirValorDialog({required this.inicial});

  final double inicial;

  @override
  State<_CorrigirValorDialog> createState() => _CorrigirValorDialogState();
}

class _CorrigirValorDialogState extends State<_CorrigirValorDialog> {
  late final _controller = TextEditingController(
    text: widget.inicial.toStringAsFixed(2).replaceAll('.', ','),
  );

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Corrigir valor'),
      content: TextField(
        controller: _controller,
        autofocus: true,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [
          FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
        ],
        decoration: const InputDecoration(prefixText: 'R\$ '),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: () {
            final v = lerValor(_controller.text);
            if (v != null && v > 0) Navigator.pop(context, v);
          },
          child: const Text('Salvar valor'),
        ),
      ],
    );
  }
}

/// Folha de recebimento: valor ja sugerido (o saldo todo) e atalhos de
/// valor, pra receber com 2 toques no caso mais comum.
class _ReceberSheet extends StatefulWidget {
  const _ReceberSheet({required this.nome, required this.saldo});

  final String nome;
  final double saldo;

  @override
  State<_ReceberSheet> createState() => _ReceberSheetState();
}

class _ReceberSheetState extends State<_ReceberSheet> {
  late final _controller = TextEditingController(
    text: widget.saldo > 0
        ? widget.saldo.toStringAsFixed(2).replaceAll('.', ',')
        : '',
  );
  String? _erro;
  Forma _forma = Forma.dinheiro;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  double? get _valor => lerValor(_controller.text);

  void _usar(double v) {
    _controller.text = v.toStringAsFixed(2).replaceAll('.', ',');
    setState(() => _erro = null);
  }

  void _confirmar() {
    final v = _valor;
    if (v == null || v <= 0) {
      setState(() => _erro = 'Digite um valor maior que zero.');
      return;
    }
    if (widget.saldo > 0 && v > widget.saldo + 0.009) {
      setState(
        () => _erro =
            'O valor é maior que o saldo em aberto '
            '(${formatarMoeda(widget.saldo)}).',
      );
      return;
    }
    Navigator.of(context).pop((v, _forma));
  }

  @override
  Widget build(BuildContext context) {
    final atalhos = <(String, double)>[
      if (widget.saldo > 0) ('Tudo', widget.saldo),
      if (widget.saldo >= 100)
        ('Metade', (widget.saldo / 2 * 100).round() / 100),
      for (final v in const [50.0, 100.0, 200.0])
        if (v < widget.saldo) (formatarMoeda(v).replaceAll(',00', ''), v),
    ];

    return Padding(
      padding: EdgeInsets.fromLTRB(
        24,
        0,
        24,
        20 + MediaQuery.of(context).viewInsets.bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Receber de ${widget.nome}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 4),
          Text(
            'Deve ${moedaTela(widget.saldo)}',
            style: TextStyle(color: VertexColors.textoSecundario),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _controller,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
            ],
            onChanged: (_) => setState(() => _erro = null),
            onSubmitted: (_) => _confirmar(),
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w700,
              fontFeatures: tabular,
            ),
            decoration: InputDecoration(
              labelText: 'Valor recebido',
              prefixText: 'R\$ ',
              errorText: _erro,
            ),
          ),
          if (atalhos.isNotEmpty) ...[
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final (rotulo, v) in atalhos)
                  ActionChip(label: Text(rotulo), onPressed: () => _usar(v)),
              ],
            ),
          ],
          const SizedBox(height: 16),
          Text(
            'Como pagou?',
            style: TextStyle(color: VertexColors.textoSecundario),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final f in Forma.values)
                if (f != Forma.crediario)
                  ChoiceChip(
                    label: Text(f.rotulo),
                    selected: _forma == f,
                    onSelected: (_) => setState(() => _forma = f),
                  ),
            ],
          ),
          const SizedBox(height: 24),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(64, 52)),
            onPressed: _confirmar,
            child: const Text('Registrar recebimento'),
          ),
        ],
      ),
    );
  }
}

/// Anotar uma compra no caderno: valor + o que foi (opcional).
class _AnotarSheet extends StatefulWidget {
  const _AnotarSheet({required this.nome});

  final String nome;

  @override
  State<_AnotarSheet> createState() => _AnotarSheetState();
}

class _AnotarSheetState extends State<_AnotarSheet> {
  final _valor = TextEditingController();
  final _descricao = TextEditingController();
  String? _erro;

  @override
  void dispose() {
    _valor.dispose();
    _descricao.dispose();
    super.dispose();
  }

  void _confirmar() {
    final v = lerValor(_valor.text);
    if (v == null || v <= 0) {
      setState(() => _erro = 'Digite um valor maior que zero.');
      return;
    }
    Navigator.of(context).pop((v, _descricao.text.trim()));
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(
        24,
        0,
        24,
        20 + MediaQuery.of(context).viewInsets.bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Anotar no caderno de ${widget.nome}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _valor,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
            ],
            onChanged: (_) => setState(() => _erro = null),
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w700,
              fontFeatures: tabular,
            ),
            decoration: InputDecoration(
              labelText: 'Valor',
              prefixText: 'R\$ ',
              errorText: _erro,
            ),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _descricao,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'O que foi (opcional)',
            ),
          ),
          const SizedBox(height: 24),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(64, 52)),
            onPressed: _confirmar,
            child: const Text('Anotar'),
          ),
        ],
      ),
    );
  }
}
