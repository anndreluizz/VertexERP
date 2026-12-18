import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../core/providers.dart';
import '../../core/valor_digitado.dart';
import 'clientes_provider.dart';

/// Cadastro rápido: só o nome é obrigatório (igual ao protótipo).
class NovoClienteScreen extends ConsumerStatefulWidget {
  const NovoClienteScreen({super.key});

  @override
  ConsumerState<NovoClienteScreen> createState() => _NovoClienteScreenState();
}

/// Rascunho: voltar de tela (ou sem querer) nao perde o que foi digitado.
/// ponytail: so' em memoria, some ao fechar o app; persistir se incomodar.
final _rascunho = <String, String>{};

class _NovoClienteScreenState extends ConsumerState<NovoClienteScreen> {
  late final _nome = TextEditingController(text: _rascunho['nome']);
  late final _telefone = TextEditingController(text: _rascunho['tel']);
  late final _limite = TextEditingController(text: _rascunho['limite']);
  int _passo = 0; // 0..2
  bool _salvando = false;
  String? _erro;

  void _guardar() {
    _rascunho['nome'] = _nome.text;
    _rascunho['tel'] = _telefone.text;
    _rascunho['limite'] = _limite.text;
  }

  void _proximo() {
    if (_passo == 0 && _nome.text.trim().isEmpty) {
      setState(() => _erro = 'Diga o nome do cliente.');
      return;
    }
    setState(() {
      _erro = null;
      _passo++;
    });
  }

  @override
  void dispose() {
    _nome.dispose();
    _telefone.dispose();
    _limite.dispose();
    super.dispose();
  }

  Future<void> _salvar() async {
    final nome = _nome.text.trim();
    if (nome.isEmpty) {
      setState(() => _erro = 'Diga o nome do cliente.');
      return;
    }
    final limite = lerValor(_limite.text);
    if (_limite.text.trim().isNotEmpty && (limite == null || limite < 0)) {
      setState(() => _erro = 'Limite inválido. Ex.: 1500 ou 1.500,00');
      return;
    }
    setState(() {
      _salvando = true;
      _erro = null;
    });
    try {
      final tel = _telefone.text.trim();
      await ref
          .read(apiClientProvider)
          .dio
          .post(
            '/clientes/',
            data: {
              'nome': nome,
              if (tel.isNotEmpty) 'telefone': tel,
              'limite_credito': ?limite,
            },
          );
      _rascunho.clear();
      ref.invalidate(clientesProvider);
      if (mounted) Navigator.of(context).pop(nome);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _salvando = false;
        _erro = mensagemDeErro(e, fallback: 'Não foi possível salvar.');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final ultimo = _passo == 2;
    const titulos = ['Nome', 'Contato', 'Limite do caderno'];
    const botoes = ['Continuar para o contato', 'Continuar para o limite'];

    return PopScope(
      // voltar com Android/gesto volta um passo, nao sai do cadastro
      canPop: _passo == 0,
      onPopInvokedWithResult: (pop, _) {
        if (!pop) setState(() => _passo--);
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('Novo cliente')),
        body: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              'Passo ${_passo + 1} de 3 · ${titulos[_passo]}',
              style: Theme.of(context).textTheme.labelLarge,
            ),
            const SizedBox(height: 8),
            LinearProgressIndicator(
              value: (_passo + 1) / 3,
              minHeight: 6,
              borderRadius: BorderRadius.circular(3),
            ),
            const SizedBox(height: 24),
            if (_passo == 0)
              TextField(
                controller: _nome,
                autofocus: true,
                onChanged: (_) => _guardar(),
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
                onSubmitted: (_) => _proximo(),
                decoration: const InputDecoration(labelText: 'Nome'),
              ),
            if (_passo == 1)
              TextField(
                controller: _telefone,
                autofocus: true,
                onChanged: (_) => _guardar(),
                keyboardType: TextInputType.phone,
                inputFormatters: [
                  FilteringTextInputFormatter.allow(RegExp(r'[0-9 ()+-]')),
                ],
                decoration: const InputDecoration(
                  labelText: 'WhatsApp (opcional)',
                ),
              ),
            if (_passo == 2)
              TextField(
                controller: _limite,
                autofocus: true,
                onChanged: (_) => _guardar(),
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                inputFormatters: soNumeros,
                decoration: const InputDecoration(
                  labelText: 'Limite do caderno em R\$ (opcional)',
                ),
              ),
            if (_erro != null) ...[
              const SizedBox(height: 16),
              Text(
                _erro!,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ],
            const SizedBox(height: 24),
            FilledButton(
              style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
              onPressed: _salvando ? null : (ultimo ? _salvar : _proximo),
              child: Text(
                ultimo
                    ? (_salvando ? 'Salvando...' : 'Salvar cliente')
                    : botoes[_passo],
              ),
            ),
            if (_passo > 0)
              TextButton(
                onPressed: () => setState(() => _passo--),
                child: const Text('Voltar um passo'),
              ),
          ],
        ),
      ),
    );
  }
}
