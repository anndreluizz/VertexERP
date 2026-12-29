import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/formatadores.dart';
import '../../core/providers.dart';
import '../../core/valor_digitado.dart';
import '../../models/cliente.dart';
import '../../theme/componentes.dart';
import '../../theme/vertex_colors.dart';
import '../clientes/clientes_provider.dart';
import '../clientes/novo_cliente_screen.dart';
import 'desconto_sheet.dart';
import 'venda_concluida_screen.dart';
import 'venda_logica.dart';
import 'vender_provider.dart';

/// Passo 2: formas de pagamento (até 2), troco, crediário, "Falta pagar".
class PagamentoScreen extends ConsumerStatefulWidget {
  const PagamentoScreen({super.key});

  @override
  ConsumerState<PagamentoScreen> createState() => _PagamentoScreenState();
}

class _PagamentoScreenState extends ConsumerState<PagamentoScreen> {
  final _valor = TextEditingController();
  Forma _forma = Forma.dinheiro;
  int? _clienteId;
  String? _erro;
  bool _enviando = false;

  int get _subtotal => totalCarrinho(ref.read(carrinhoProvider));
  int get _total => _subtotal - ref.read(descontoProvider);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _sugerirFalta());
  }

  @override
  void dispose() {
    _valor.dispose();
    super.dispose();
  }

  static String _texto(int centavos) =>
      (centavos / 100).toStringAsFixed(2).replaceAll('.', ',');

  int? get _digitado {
    final v = lerValor(_valor.text);
    return v == null ? null : (v * 100).round();
  }

  void _sugerirFalta() {
    final falta = faltaPagar(_total, ref.read(pagamentosProvider));
    _valor.text = falta > 0 ? _texto(falta) : '';
    setState(() => _erro = null);
  }

  /// "Cliente deu" no dinheiro pode passar do que falta (vira troco).
  String? get _previa {
    final v = _digitado;
    if (v == null || v <= 0) return null;
    final falta = faltaPagar(_total, ref.read(pagamentosProvider));
    if (_forma == Forma.dinheiro) {
      final aplicado = v < falta ? v : falta;
      final troco = v - aplicado;
      if (troco > 0) {
        return 'Troco para o cliente: ${formatarMoeda(troco / 100)}';
      }
      if (aplicado < falta) {
        return 'Depois disso ainda falta pagar '
            '${formatarMoeda((falta - aplicado) / 100)}.';
      }
      return null;
    }
    return v < falta
        ? 'Depois disso ainda falta pagar ${formatarMoeda((falta - v) / 100)}.'
        : null;
  }

  void _adicionar() {
    final digitado = _digitado;
    final atuais = ref.read(pagamentosProvider);
    final falta = faltaPagar(_total, atuais);
    if (digitado == null) {
      setState(() => _erro = 'Informe um valor maior que zero.');
      return;
    }
    try {
      final novo = _forma == Forma.dinheiro
          ? Pagamento(
              forma: Forma.dinheiro,
              valor: digitado < falta ? digitado : falta,
              recebido: digitado,
            )
          : Pagamento(forma: _forma, valor: digitado, clienteId: _clienteId);
      ref.read(pagamentosProvider.notifier).state = adicionarPagamento(
        _total,
        atuais,
        novo,
      );
      final restantes = Forma.values.where(
        (f) => !ref.read(pagamentosProvider).any((p) => p.forma == f),
      );
      _forma = restantes.firstOrNull ?? _forma;
      _clienteId = null;
      _sugerirFalta();
    } on ErroVenda catch (e) {
      setState(() => _erro = e.mensagem);
    }
  }

  Future<void> _mudarDesconto() async {
    final novo = await showModalBottomSheet<int>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => DescontoSheet(
        subtotal: _subtotal,
        atual: ref.read(descontoProvider),
        semLimite:
            ref.read(sessaoControllerProvider).usuario?.descontoSemLimite ??
            false,
      ),
    );
    if (novo == null || !mounted) return;
    // o total mudou: os pagamentos já lançados são refeitos
    ref.read(descontoProvider.notifier).state = novo;
    _clienteId = null;
    _sugerirFalta();
  }

  Future<void> _novoCliente() async {
    final nome = await Navigator.of(context).push<String>(
      MaterialPageRoute(builder: (_) => const NovoClienteScreen()),
    );
    if (nome == null || !mounted) return;
    final lista = await ref.read(clientesProvider.future);
    final novo = lista.where((c) => c.nome == nome).lastOrNull;
    if (novo != null && mounted) setState(() => _clienteId = novo.id);
  }

  Future<void> _concluir(List<Cliente> clientes) async {
    setState(() {
      _enviando = true;
      _erro = null;
    });
    try {
      final resultado = await ref
          .read(venderActionsProvider)
          .concluir(
            nomeCliente: (id) =>
                clientes.where((c) => c.id == id).firstOrNull?.nome ?? '',
          );
      if (!mounted) return;
      HapticFeedback.lightImpact(); // venda fechada
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(
          builder: (_) => VendaConcluidaScreen(venda: resultado),
        ),
      );
    } on ErroVenda catch (e) {
      if (mounted) setState(() => _erro = e.mensagem);
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final desconto = ref.watch(descontoProvider);
    final pagamentos = ref.watch(pagamentosProvider);
    final clientes = ref.watch(clientesProvider).valueOrNull ?? const [];
    final total = _total;
    final falta = faltaPagar(total, pagamentos);
    final formasLivres = Forma.values
        .where((f) => !pagamentos.any((p) => p.forma == f))
        .toList();
    final podeAdicionar = falta > 0 && pagamentos.length < 2;

    return Scaffold(
      appBar: AppBar(title: const Text('Pagamento')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (desconto > 0) ...[
                    _Linha('Subtotal', formatarMoeda(_subtotal / 100)),
                    _Linha('Desconto', '- ${formatarMoeda(desconto / 100)}'),
                  ],
                  _Linha('Total da venda', formatarMoeda(total / 100)),
                  _Linha('Já pago', formatarMoeda((total - falta) / 100)),
                  const SizedBox(height: 8),
                  Text(
                    'Falta pagar',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: VertexColors.textoSecundario,
                    ),
                  ),
                  Text(
                    formatarMoeda(falta / 100),
                    style: TextStyle(
                      fontSize: 30,
                      fontWeight: FontWeight.w700,
                      fontFeatures: tabular,
                      color: falta == 0
                          ? VertexColors.sucesso
                          : VertexColors.alertaTexto,
                    ),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 48),
                    ),
                    onPressed: _enviando ? null : _mudarDesconto,
                    icon: const Icon(Icons.local_offer_outlined, size: 18),
                    label: Text(
                      desconto > 0 ? 'Mudar desconto' : 'Dar desconto',
                    ),
                  ),
                ],
              ),
            ),
          ),
          for (var i = 0; i < pagamentos.length; i++)
            Card(
              child: ListTile(
                title: Text(
                  pagamentos[i].forma.rotulo,
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                subtitle:
                    pagamentos[i].troco != null && pagamentos[i].troco! > 0
                    ? Text(
                        'Recebido ${formatarMoeda(pagamentos[i].recebido! / 100)}'
                        ' · troco ${formatarMoeda(pagamentos[i].troco! / 100)}',
                      )
                    : null,
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      formatarMoeda(pagamentos[i].valor / 100),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    IconButton(
                      tooltip: 'Remover este pagamento',
                      icon: const Icon(Icons.delete_outline_outlined),
                      onPressed: () {
                        ref.read(pagamentosProvider.notifier).state = [
                          ...pagamentos,
                        ]..removeAt(i);
                        setState(
                          () => _forma = formasLivres.firstOrNull ?? _forma,
                        );
                        WidgetsBinding.instance.addPostFrameCallback(
                          (_) => _sugerirFalta(),
                        );
                      },
                    ),
                  ],
                ),
              ),
            ),
          if (podeAdicionar)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final f in formasLivres)
                          ChoiceChip(
                            label: Text(f.rotulo),
                            selected: _forma == f,
                            onSelected: (_) => setState(() {
                              _forma = f;
                              _erro = null;
                            }),
                          ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: _valor,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      inputFormatters: [
                        FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                      ],
                      onChanged: (_) => setState(() => _erro = null),
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w700,
                        fontFeatures: tabular,
                      ),
                      decoration: InputDecoration(
                        labelText: _forma == Forma.dinheiro
                            ? 'Cliente deu (R\$)'
                            : 'Valor (R\$)',
                        prefixText: 'R\$ ',
                      ),
                    ),
                    if (_forma == Forma.crediario) ...[
                      const SizedBox(height: 16),
                      DropdownButtonFormField<int>(
                        key: ValueKey(_clienteId),
                        initialValue: _clienteId,
                        isExpanded: true,
                        hint: const Text('Escolha o cliente…'),
                        decoration: const InputDecoration(
                          labelText: 'Cliente do crediário',
                        ),
                        items: [
                          for (final c in clientes)
                            DropdownMenuItem(value: c.id, child: Text(c.nome)),
                        ],
                        onChanged: (v) => setState(() {
                          _clienteId = v;
                          _erro = null;
                        }),
                      ),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton.icon(
                          icon: const Icon(
                            Icons.person_add_alt_1_outlined,
                            size: 18,
                          ),
                          label: const Text('Novo cliente'),
                          onPressed: _novoCliente,
                        ),
                      ),
                    ],
                    if (_previa case final previa?)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(
                          previa,
                          style: TextStyle(
                            color: VertexColors.sucesso,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    const SizedBox(height: 16),
                    OutlinedButton(
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(0, 48),
                      ),
                      onPressed: _adicionar,
                      child: const Text('Adicionar pagamento'),
                    ),
                  ],
                ),
              ),
            ),
          if (_erro != null)
            Container(
              margin: const EdgeInsets.only(top: 4),
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: VertexColors.erroClaro,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Text(
                _erro!,
                style: TextStyle(
                  color: VertexColors.erro,
                  fontWeight: FontWeight.w500,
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
              Expanded(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      falta == 0 ? 'Tudo pago' : 'Falta pagar',
                      style: TextStyle(
                        fontSize: 12,
                        color: VertexColors.textoSecundario,
                      ),
                    ),
                    Text(
                      formatarMoeda(falta / 100),
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w700,
                        fontFeatures: tabular,
                      ),
                    ),
                  ],
                ),
              ),
              FilledButton(
                style: FilledButton.styleFrom(minimumSize: const Size(0, 50)),
                onPressed: falta == 0 && !_enviando
                    ? () => _concluir(clientes)
                    : null,
                child: _enviando
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Text('Concluir venda'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Linha extends StatelessWidget {
  const _Linha(this.rotulo, this.valor);

  final String rotulo;
  final String valor;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 3),
    child: Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(rotulo),
        Text(valor, style: const TextStyle(fontWeight: FontWeight.w700)),
      ],
    ),
  );
}
