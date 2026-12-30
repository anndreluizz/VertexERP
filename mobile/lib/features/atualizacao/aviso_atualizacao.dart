// Atualização do app: a tela cheia obrigatória, que baixa e instala, e o aviso
// que fica no início quando não deu para atualizar.
import 'package:flutter/material.dart';

import '../../core/atualizacao.dart';
import '../../theme/avisos.dart';
import '../../theme/vertex_colors.dart';

/// Uma só para o app todo.
final atualizacao = Atualizacao('erp');

class AvisoAtualizacao extends StatefulWidget {
  const AvisoAtualizacao({super.key, this.de, this.naFrente = true});

  final Atualizacao? de; // os testes passam outra
  final bool naFrente; // falso = o app está em outra aba

  @override
  State<AvisoAtualizacao> createState() => _AvisoAtualizacaoState();
}

class _AvisoAtualizacaoState extends State<AvisoAtualizacao>
    with WidgetsBindingObserver {
  Atualizacao get _a => widget.de ?? atualizacao;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  // Roda ao abrir e também quando a tela que estava por cima do início fecha.
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (ModalRoute.of(context)?.isCurrent ?? false) _conferir();
  }

  @override
  void didUpdateWidget(AvisoAtualizacao antes) {
    super.didUpdateWidget(antes);
    if (widget.naFrente && !antes.naFrente) _conferir();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _conferir();
  }

  /// Só abre no início, nunca por cima de outra tela: não pode interromper
  /// uma venda. A atualização cobra assim que a pessoa volta para cá.
  Future<void> _conferir() async {
    await _a.conferir();
    if (!mounted) return;
    final n = _a.nova;
    if (n == null || _a.oferecida == n.codigo) return;
    if (!(ModalRoute.of(context)?.isCurrent ?? false)) return;
    if (!widget.naFrente) return;
    await abrirAtualizacao(context, _a);
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _a,
    builder: (context, _) {
      final n = _a.nova;
      if (n == null) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
        child: Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                Icon(
                  Icons.system_update_outlined,
                  color: VertexColors.primaria,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    'Tem versão nova: ${n.versao}',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed: () => abrirAtualizacao(context, _a),
                  child: const Text('Atualizar'),
                ),
              ],
            ),
          ),
        ),
      );
    },
  );
}

Future<void> abrirAtualizacao(BuildContext context, Atualizacao a) {
  a.oferecida = a.nova?.codigo;
  return Navigator.of(context, rootNavigator: true).push(
    MaterialPageRoute<void>(
      fullscreenDialog: true,
      builder: (_) => AtualizacaoTela(de: a),
    ),
  );
}

/// Obrigatória: não volta nem fecha. Só se der erro aparece uma saída, para
/// ninguém ficar sem vender por causa da internet.
class AtualizacaoTela extends StatelessWidget {
  const AtualizacaoTela({super.key, required this.de});

  final Atualizacao de;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: de,
    builder: (context, _) {
      final t = Theme.of(context).textTheme;
      final n = de.nova;
      final p = de.progresso;
      final erro = de.erro;
      final (titulo, apoio) = switch (null) {
        _ when p != null => ('Atualizando...', 'Não feche o app até terminar.'),
        _ when n == null => ('Tudo certo', 'Você já está na versão mais nova.'),
        _ when erro != null => ('Não deu para atualizar', erro),
        _ when de.baixada => (
          'Falta só instalar',
          'Toque em Atualizar na janela do Android. Se ela fechou, toque no botão abaixo.',
        ),
        _ => (
          'Tem versão nova',
          'Versão ${n.versao}, ${n.megas}. Atualize para continuar. Você continua conectado à loja.',
        ),
      };
      return PopScope(
        canPop: p == null && (n == null || erro != null),
        child: Scaffold(
          body: SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(
                    child: Center(
                      child: SingleChildScrollView(
                        child: Column(
                          children: [
                            Container(
                              width: 96,
                              height: 96,
                              decoration: BoxDecoration(
                                color: VertexColors.primariaClara,
                                shape: BoxShape.circle,
                              ),
                              child: Icon(
                                Icons.system_update_outlined,
                                size: 44,
                                color: VertexColors.primaria,
                              ),
                            ),
                            const SizedBox(height: 24),
                            Text(
                              titulo,
                              style: t.headlineMedium,
                              textAlign: TextAlign.center,
                            ),
                            const SizedBox(height: 8),
                            Text(
                              apoio,
                              style: t.bodyLarge?.copyWith(
                                color: erro != null && p == null
                                    ? VertexColors.erro
                                    : null,
                              ),
                              textAlign: TextAlign.center,
                            ),
                            if (n != null &&
                                p == null &&
                                erro == null &&
                                !de.baixada &&
                                n.novidades.isNotEmpty) ...[
                              const SizedBox(height: 24),
                              Align(
                                alignment: Alignment.centerLeft,
                                child: Text(
                                  'O que mudou',
                                  style: t.titleMedium,
                                ),
                              ),
                              for (final x in n.novidades)
                                Padding(
                                  padding: const EdgeInsets.only(top: 8),
                                  child: Row(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Icon(
                                        Icons.check,
                                        size: 20,
                                        color: VertexColors.primaria,
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: Text(x, style: t.bodyLarge),
                                      ),
                                    ],
                                  ),
                                ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  if (p != null) ...[
                    LinearProgressIndicator(
                      value: p == 0 ? null : p,
                      minHeight: 10,
                      borderRadius: BorderRadius.circular(99),
                      color: VertexColors.primaria,
                      backgroundColor: VertexColors.borda,
                    ),
                    const SizedBox(height: 10),
                    Text(
                      p == 0 || n == null
                          ? 'Preparando...'
                          : p == 1
                          ? 'Conferindo o arquivo...'
                          : 'Baixando: ${(p * 100).floor()}% de ${n.megas}',
                      style: t.bodyMedium,
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 24),
                  ] else if (n == null)
                    FilledButton(
                      onPressed: () => Navigator.of(context).pop(),
                      child: const Text('Voltar'),
                    )
                  else ...[
                    FilledButton(
                      onPressed: de.atualizar,
                      child: Text(
                        erro != null
                            ? 'Tentar de novo'
                            : de.baixada
                            ? 'Instalar'
                            : 'Atualizar',
                      ),
                    ),
                    if (erro != null) ...[
                      const SizedBox(height: 8),
                      TextButton(
                        onPressed: () => Navigator.of(context).pop(),
                        child: const Text('Continuar sem atualizar'),
                      ),
                    ],
                  ],
                ],
              ),
            ),
          ),
        ),
      );
    },
  );
}

/// Pelo menu: confere na hora e sempre responde alguma coisa.
Future<void> procurarAtualizacao(
  BuildContext context, {
  Atualizacao? de,
}) async {
  final a = de ?? atualizacao;
  final soube = await a.conferir(agora: true);
  if (!context.mounted) return;
  if (soube && a.nova != null) {
    return abrirAtualizacao(context, a);
  }
  toast(
    context,
    soube
        ? 'Você já está na versão mais nova (${a.instalada}).'
        : 'Não deu para conferir agora. Veja a internet e tente de novo.',
  );
}
