import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import '../../theme/avisos.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../core/api_client.dart';
import '../../core/providers.dart';
import '../../core/valor_digitado.dart';
import '../../models/produto.dart';
import '../../theme/vertex_colors.dart';
import '../financeiro/escolher_anexo.dart';
import '../financeiro/financeiro_provider.dart' show AnexoEscolhido;
import 'estoque_provider.dart';
import 'somar_estoque.dart';

/// Novo produto pelo celular: o essencial do cartao "Principal" do
/// Desktop (codigo, nome, categoria, precos, estoque) + foto. Codigo
/// lido pela camera; codigo que ja existe vira entrada de estoque,
/// mesma regra do Desktop.
class CadastroProdutoScreen extends ConsumerStatefulWidget {
  const CadastroProdutoScreen({super.key, this.voltarComProduto = false});

  /// Aberta pelo PDV: ao salvar, fecha a tela devolvendo o [Produto]
  /// criado pra ele ja entrar no carrinho.
  final bool voltarComProduto;

  @override
  ConsumerState<CadastroProdutoScreen> createState() =>
      _CadastroProdutoScreenState();
}

class _CadastroProdutoScreenState extends ConsumerState<CadastroProdutoScreen> {
  final _codigo = TextEditingController();
  final _nome = TextEditingController();
  final _categoria = TextEditingController();
  final _precoVenda = TextEditingController();
  final _precoCusto = TextEditingController();
  final _estoque = TextEditingController();
  List<String> _categorias = const [];
  AnexoEscolhido? _foto;
  bool _enviando = false;
  String? _conferido;

  Map<String, dynamic>? get _comLoja {
    final lojaId = ref.read(lojaFiltroProvider);
    return lojaId != null ? {'loja_id': lojaId} : null;
  }

  @override
  void initState() {
    super.initState();
    // no PDV o produto cadastrado vai direto pro carrinho, e o app nao
    // vende item com estoque 0: sugere 1 (o campo continua editavel)
    if (widget.voltarComProduto) _estoque.text = '1';
    _carregarCategorias();
  }

  @override
  void dispose() {
    for (final c in [
      _codigo,
      _nome,
      _categoria,
      _precoVenda,
      _precoCusto,
      _estoque,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _carregarCategorias() async {
    try {
      final resposta = await ref
          .read(apiClientProvider)
          .dio
          .get('/categorias/', queryParameters: {'recentes': true});
      // a usada por ultimo primeiro (ordem vem do servidor)
      final nomes = [
        for (final c in resposta.data as List<dynamic>)
          if (c['ativo'] == true) c['nome'] as String,
      ];
      if (mounted) setState(() => _categorias = nomes);
    } catch (_) {
      // sem a lista ainda da' pra digitar a categoria
    }
  }

  void _avisar(String texto) {
    toast(context, texto);
  }

  Future<void> _lerCodigo() async {
    final codigo = await Navigator.of(context).push<String>(
      MaterialPageRoute(builder: (_) => const LeitorCodigoScreen()),
    );
    if (codigo == null || !mounted) return;
    _codigo.text = codigo;
    await _conferirCodigo();
  }

  /// Codigo ja cadastrado? Oferece somar ao estoque em vez de
  /// cadastrar de novo (GET /pdv/produto acha por codigo interno ou
  /// de barras -- a mesma busca do Desktop).
  Future<void> _conferirCodigo() async {
    final codigo = _codigo.text.trim();
    // Enter e sair do campo chegam juntos: confere cada codigo uma vez
    if (codigo.isEmpty || codigo == _conferido) return;
    _conferido = codigo;

    final Map<String, dynamic> produto;
    try {
      final resposta = await ref
          .read(apiClientProvider)
          .dio
          .get(
            '/pdv/produto/${Uri.encodeComponent(codigo)}',
            queryParameters: _comLoja,
          );
      produto = resposta.data as Map<String, dynamic>;
    } on DioException catch (e) {
      // servidor respondeu "nao achei" = produto novo, segue o cadastro
      if (e.response == null) {
        _conferido = null; // sem conexao: tenta de novo na proxima
        if (mounted) {
          _avisar('Sem conexão com o servidor para conferir o código.');
        }
      }
      return;
    }
    if (!mounted) return;

    await somarAoEstoque(
      context,
      ref,
      id: produto['id'] as int,
      nome: produto['nome'] as String,
      codigo: produto['codigo'] as String,
      estoque: produto['estoque'] as num,
      titulo: 'Produto já cadastrado',
      motivo: 'Entrada pelo cadastro de produto (app)',
    );
    if (!mounted) return;
    _codigo.clear();
    _conferido = null;
  }

  /// "12,50" e "1.234,50" (teclado BR) e "12.50" (teclado US).
  double? _valor(TextEditingController c) {
    final t = c.text.trim();
    return double.tryParse(
      t.contains(',') ? t.replaceAll('.', '').replaceAll(',', '.') : t,
    );
  }

  Future<void> _salvar() async {
    final nome = _nome.text.trim().toUpperCase();
    final precoVenda = _valor(_precoVenda);
    if (nome.isEmpty) return _avisar('Informe o nome do produto.');
    if (precoVenda == null || precoVenda <= 0) {
      return _avisar('Informe o preço de venda.');
    }

    final codigoBarras = _codigo.text.trim();
    setState(() => _enviando = true);
    try {
      final resposta = await ref
          .read(apiClientProvider)
          .dio
          .post(
            '/produtos/',
            queryParameters: _comLoja,
            data: {
              // vazio = backend gera o proximo codigo interno (0001...)
              'codigo': codigoBarras,
              'codigo_barras': codigoBarras.isEmpty ? null : codigoBarras,
              'nome': nome,
              'categoria': _categoria.text.trim().isEmpty
                  ? null
                  : _categoria.text.trim().toUpperCase(),
              'preco_venda': precoVenda,
              'preco_custo': _valor(_precoCusto) ?? 0,
              'estoque': int.tryParse(_estoque.text.trim()) ?? 0,
              'foto_base64': _foto == null ? null : base64Encode(_foto!.bytes),
            },
          );
      ref.invalidate(produtosProvider);
      if (!mounted) return;
      if (widget.voltarComProduto && resposta.data is Map<String, dynamic>) {
        Navigator.of(
          context,
        ).pop(Produto.fromJson(resposta.data as Map<String, dynamic>));
        return;
      }
      _avisar('$nome cadastrado.');
      // pronto pro proximo produto
      for (final c in [_codigo, _nome, _precoVenda, _precoCusto, _estoque]) {
        c.clear();
      }
      setState(() => _foto = null);
    } catch (e) {
      if (mounted) {
        _avisar(
          mensagemDeErro(e, fallback: 'Não foi possível cadastrar o produto.'),
        );
      }
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }

  InputDecoration _campo(String rotulo, {String? prefixo}) => InputDecoration(
    labelText: rotulo,
    prefixText: prefixo,
    border: const OutlineInputBorder(),
  );

  @override
  Widget build(BuildContext context) {
    const numero = TextInputType.numberWithOptions(decimal: true);

    return Scaffold(
      appBar: AppBar(title: const Text('Novo produto')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            Focus(
              // quem digita o codigo e vai direto pro nome nao aperta
              // Enter: confere ao sair do campo tambem
              onFocusChange: (focado) {
                if (!focado) _conferirCodigo();
              },
              child: TextField(
                controller: _codigo,
                textInputAction: TextInputAction.next,
                onSubmitted: (_) => _conferirCodigo(),
                decoration: _campo('Código de barras').copyWith(
                  helperText: 'Vazio = o sistema gera um código interno',
                  suffixIcon: IconButton(
                    tooltip: 'Ler com a câmera',
                    icon: const Icon(Icons.qr_code_scanner_outlined),
                    onPressed: _lerCodigo,
                  ),
                ),
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _nome,
              textCapitalization: TextCapitalization.characters,
              textInputAction: TextInputAction.next,
              decoration: _campo('Nome'),
            ),
            const SizedBox(height: 16),
            DropdownMenu<String>(
              controller: _categoria,
              expandedInsets: EdgeInsets.zero,
              enableFilter: true,
              requestFocusOnTap: true,
              label: const Text('Categoria'),
              dropdownMenuEntries: [
                for (final c in _categorias)
                  DropdownMenuEntry(value: c, label: c),
              ],
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _precoVenda,
                    keyboardType: numero,
                    inputFormatters: soNumeros,
                    decoration: _campo('Preço de venda', prefixo: 'R\$ '),
                  ),
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: TextField(
                    controller: _precoCusto,
                    keyboardType: numero,
                    inputFormatters: soNumeros,
                    decoration: _campo('Custo', prefixo: 'R\$ '),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _estoque,
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              decoration: _campo('Estoque inicial'),
            ),
            const SizedBox(height: 16),
            OutlinedButton.icon(
              onPressed: () async {
                final foto = await escolherAnexoComprovante(context);
                if (foto != null && mounted) setState(() => _foto = foto);
              },
              icon: Icon(
                _foto == null
                    ? Icons.photo_camera_outlined
                    : Icons.check_circle_outline_outlined,
              ),
              label: Text(_foto == null ? 'Foto (opcional)' : 'Foto escolhida'),
            ),
            const SizedBox(height: 32),
            FilledButton(
              onPressed: _enviando ? null : _salvar,
              style: FilledButton.styleFrom(
                backgroundColor: VertexColors.secundaria,
                padding: const EdgeInsets.symmetric(vertical: 16),
              ),
              child: _enviando
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.white,
                      ),
                    )
                  : const Text('Cadastrar'),
            ),
          ],
        ),
      ),
    );
  }
}

class LeitorCodigoScreen extends StatefulWidget {
  const LeitorCodigoScreen({super.key});

  @override
  State<LeitorCodigoScreen> createState() => LeitorCodigoScreenState();
}

class LeitorCodigoScreenState extends State<LeitorCodigoScreen> {
  bool _lido = false;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Aponte para o código')),
      body: MobileScanner(
        onDetect: (captura) {
          final valor = captura.barcodes.firstOrNull?.rawValue;
          // a camera detecta varias vezes por segundo -- sai so' uma
          if (_lido || valor == null || valor.isEmpty) return;
          _lido = true;
          Navigator.of(context).pop(valor);
        },
      ),
    );
  }
}
