import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart' show Options, ResponseType;
import 'package:flutter/material.dart';
import '../../theme/avisos.dart';
import '../../theme/skeleton.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/api_client.dart';
import '../../core/mensagem_lembrete.dart';
import '../../core/providers.dart';

final _configProvider = FutureProvider.autoDispose<Map<String, dynamic>>((
  ref,
) async {
  final r = await ref.read(apiClientProvider).dio.get('/configuracoes/');
  return r.data as Map<String, dynamic>;
});

final _logoProvider = FutureProvider.autoDispose<Uint8List?>((ref) async {
  try {
    final r = await ref
        .read(apiClientProvider)
        .dio
        .get<List<int>>(
          '/configuracoes/logo',
          options: Options(responseType: ResponseType.bytes),
        );
    return Uint8List.fromList(r.data ?? const []);
  } catch (_) {
    return null;
  }
});

/// Dados da loja, logo, Chave Pix e mensagem de lembrete.
/// Só o administrador altera os dados da loja; a mensagem é de cada aparelho.
class DadosLojaScreen extends ConsumerStatefulWidget {
  const DadosLojaScreen({super.key});

  @override
  ConsumerState<DadosLojaScreen> createState() => _DadosLojaScreenState();
}

class _DadosLojaScreenState extends ConsumerState<DadosLojaScreen> {
  final _nome = TextEditingController();
  final _telefone = TextEditingController();
  final _endereco = TextEditingController();
  final _pixChave = TextEditingController();
  final _pixNome = TextEditingController();
  final _pixCidade = TextEditingController();
  final _mensagem = TextEditingController();
  bool _carregado = false;
  bool _salvando = false;
  String? _logoNovo; // base64 escolhido agora
  Uint8List? _logoNovoBytes;

  @override
  void initState() {
    super.initState();
    MensagemLembrete.ler().then((m) {
      if (mounted) _mensagem.text = m;
    });
  }

  @override
  void dispose() {
    for (final c in [
      _nome,
      _telefone,
      _endereco,
      _pixChave,
      _pixNome,
      _pixCidade,
      _mensagem,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  void _preencher(Map<String, dynamic> c) {
    if (_carregado) return;
    _carregado = true;
    _nome.text = c['nome_loja'] as String? ?? '';
    _telefone.text = c['telefone'] as String? ?? '';
    _endereco.text = c['endereco'] as String? ?? '';
    _pixChave.text = c['pix_chave'] as String? ?? '';
    _pixNome.text = c['pix_nome'] as String? ?? '';
    _pixCidade.text = c['pix_cidade'] as String? ?? '';
  }

  Future<void> _escolherLogo() async {
    final f = await ImagePicker().pickImage(
      source: ImageSource.gallery,
      maxWidth: 600,
      maxHeight: 600,
      imageQuality: 85,
    );
    if (f == null) return;
    final bytes = await f.readAsBytes();
    setState(() {
      _logoNovoBytes = bytes;
      _logoNovo = base64Encode(bytes);
    });
  }

  Future<void> _salvar(bool admin) async {
    setState(() => _salvando = true);
    try {
      await MensagemLembrete.salvar(_mensagem.text);
      if (admin) {
        await ref
            .read(apiClientProvider)
            .dio
            .put(
              '/configuracoes/',
              data: {
                'nome_loja': _nome.text.trim(),
                'telefone': _telefone.text.trim(),
                'endereco': _endereco.text.trim(),
                'pix_chave': _pixChave.text.trim(),
                'pix_nome': _pixNome.text.trim(),
                'pix_cidade': _pixCidade.text.trim(),
                'logo_base64': ?_logoNovo,
              },
            );
        ref.invalidate(_logoProvider);
        if (_nome.text.trim().isNotEmpty) {
          ref
              .read(sessaoControllerProvider.notifier)
              .atualizarNomeLoja(_nome.text.trim());
        }
      }
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Salvo.')));
    } catch (e) {
      if (!mounted) return;
      toast(context, mensagemDeErro(e, fallback: 'Não foi possível salvar.'));
    } finally {
      if (mounted) setState(() => _salvando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final admin = ref.watch(sessaoControllerProvider).usuario?.admin ?? false;
    final config = ref.watch(_configProvider);
    final logo = ref.watch(_logoProvider).valueOrNull;
    config.whenData(_preencher);

    Widget campo(TextEditingController c, String rotulo) => Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: TextField(
        controller: c,
        enabled: admin,
        decoration: InputDecoration(labelText: rotulo),
      ),
    );

    final bytes = _logoNovoBytes ?? logo;

    return Scaffold(
      appBar: AppBar(title: const Text('Dados da loja')),
      body: config.when(
        loading: () => const SkeletonList(),
        error: (_, _) => const Center(
          child: Text(
            'Não foi possível carregar os dados. Puxe a tela para baixo para tentar de novo.',
          ),
        ),
        data: (_) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Center(
              child: InkWell(
                onTap: admin ? _escolherLogo : null,
                borderRadius: BorderRadius.circular(16),
                child: Container(
                  width: 96,
                  height: 96,
                  clipBehavior: Clip.antiAlias,
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: Theme.of(context).dividerColor),
                  ),
                  child: bytes != null && bytes.isNotEmpty
                      ? Image.memory(
                          bytes,
                          fit: BoxFit.cover,
                          filterQuality: FilterQuality.high,
                        )
                      : const Icon(Icons.add_a_photo_outlined, size: 32),
                ),
              ),
            ),
            if (admin)
              TextButton(
                onPressed: _escolherLogo,
                child: const Text('Trocar logo da loja'),
              ),
            const SizedBox(height: 8),
            campo(_nome, 'Nome da loja'),
            campo(_telefone, 'Telefone'),
            campo(_endereco, 'Endereço'),
            const Text('Pix', style: TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            campo(_pixChave, 'Chave Pix'),
            campo(_pixNome, 'Nome no Pix'),
            campo(_pixCidade, 'Cidade no Pix'),
            if (!admin)
              const Padding(
                padding: EdgeInsets.only(bottom: 16),
                child: Text(
                  'Só o administrador altera os dados da loja.',
                  style: TextStyle(fontSize: 12.5),
                ),
              ),
            const Text(
              'Mensagem de lembrete',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _mensagem,
              minLines: 5,
              maxLines: 9,
              decoration: const InputDecoration(
                helperText:
                    'Use {nome}, {saldo} e {loja} — o app preenche sozinho.',
                helperMaxLines: 2,
              ),
            ),
            const SizedBox(height: 24),
            FilledButton(
              style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
              onPressed: _salvando ? null : () => _salvar(admin),
              child: Text(_salvando ? 'Salvando...' : 'Salvar'),
            ),
          ],
        ),
      ),
    );
  }
}
