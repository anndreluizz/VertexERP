import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../models/assinatura.dart';
import '../../theme/vertex_colors.dart';
import 'assinatura_provider.dart';

/// Dados de quem paga. Só fecha com a fatura criada: devolve o endereço dela.
Future<Uri?> abrirAssinar(
  BuildContext context, {
  required Plano plano,
  required PrecosPlanos precos,
  required String nome,
  required String documento,
  required String email,
}) => showModalBottomSheet<Uri>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  builder: (_) => _AssinarSheet(plano, precos, nome, documento, email),
);

class _AssinarSheet extends ConsumerStatefulWidget {
  const _AssinarSheet(
    this.plano,
    this.precos,
    this.nome,
    this.documento,
    this.email,
  );

  final Plano plano;
  final PrecosPlanos precos;
  final String nome;
  final String documento;
  final String email;

  @override
  ConsumerState<_AssinarSheet> createState() => _AssinarSheetState();
}

class _AssinarSheetState extends ConsumerState<_AssinarSheet> {
  late final _nome = TextEditingController(text: widget.nome);
  late final _documento = TextEditingController(text: widget.documento);
  late final _email = TextEditingController(text: widget.email);
  bool _enviando = false;
  String? _erro;

  @override
  void dispose() {
    _nome.dispose();
    _documento.dispose();
    _email.dispose();
    super.dispose();
  }

  Future<void> _continuar() async {
    if (_enviando) return;
    final nome = _nome.text.trim();
    final email = _email.text.trim();
    final documento = _documento.text.replaceAll(RegExp(r'[^0-9A-Za-z]'), '');
    final erro = nome.length < 2
        ? 'Informe o nome.'
        : documento.length != 11 && documento.length != 14
        ? 'Confira o CPF ou CNPJ.'
        : !RegExp(r'^\S+@\S+\.\S+$').hasMatch(email)
        ? 'Confira o e-mail.'
        : null;
    if (erro != null) {
      setState(() => _erro = erro);
      return;
    }
    setState(() {
      _enviando = true;
      _erro = null;
    });
    try {
      final url = await ref
          .read(assinaturaActionsProvider)
          .assinar(
            widget.plano,
            nome: nome,
            documento: documento,
            email: email,
          );
      if (mounted) Navigator.of(context).pop(url);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _enviando = false;
        _erro = mensagemDeErro(e, fallback: 'Não foi possível abrir a fatura.');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    return PopScope(
      canPop: !_enviando,
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          20,
          24,
          20,
          24 + MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Plano ${widget.plano.nome.toLowerCase()}',
              style: tema.titleLarge,
            ),
            const SizedBox(height: 4),
            Text(
              widget.precos.preco(widget.plano),
              style: tema.bodyLarge?.copyWith(color: VertexColors.primaria),
            ),
            const SizedBox(height: 20),
            TextField(
              controller: _nome,
              enabled: !_enviando,
              textCapitalization: TextCapitalization.words,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(
                labelText: 'Nome da loja ou do responsável',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _documento,
              enabled: !_enviando,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: 'CPF ou CNPJ'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _email,
              enabled: !_enviando,
              keyboardType: TextInputType.emailAddress,
              autocorrect: false,
              onSubmitted: (_) => _continuar(),
              decoration: const InputDecoration(labelText: 'E-mail'),
            ),
            const SizedBox(height: 12),
            Text(
              widget.plano == Plano.parcelado
                  ? '${widget.precos.detalhe(widget.plano)} O cartão precisa '
                        'ter limite para o total.'
                  : 'Na próxima página, no site do Asaas, você escolhe Pix, '
                        'boleto ou cartão.',
              style: tema.bodySmall,
            ),
            if (_erro != null) ...[
              const SizedBox(height: 12),
              Semantics(
                liveRegion: true,
                child: Text(
                  _erro!,
                  style: tema.bodyMedium?.copyWith(color: VertexColors.erro),
                ),
              ),
            ],
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _enviando ? null : _continuar,
              child: Text(_enviando ? 'Abrindo...' : 'Ir para o pagamento'),
            ),
          ],
        ),
      ),
    );
  }
}
