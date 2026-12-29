// Aviso "Tem versão nova", com o botão que baixa e instala.
import 'package:flutter/material.dart';

import '../../core/atualizacao.dart';
import '../../theme/avisos.dart';
import '../../theme/vertex_colors.dart';

/// Uma só para o app todo: o download segue mesmo trocando de aba.
final atualizacao = Atualizacao('erp');

class AvisoAtualizacao extends StatefulWidget {
  const AvisoAtualizacao({super.key, this.de});

  final Atualizacao? de; // os testes passam outra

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
    _a.conferir();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _a.conferir();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _a,
    builder: (context, _) {
      final n = _a.nova;
      if (n == null) return const SizedBox.shrink();
      final t = Theme.of(context).textTheme;
      final p = _a.progresso;
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
        child: Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.system_update_outlined,
                      color: VertexColors.primaria,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'Tem versão nova: ${n.versao}',
                        style: t.titleMedium,
                      ),
                    ),
                  ],
                ),
                for (final x in n.novidades)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text('• $x', style: t.bodyMedium),
                  ),
                const SizedBox(height: 8),
                if (p != null) ...[
                  LinearProgressIndicator(
                    value: p == 0 ? null : p,
                    minHeight: 8,
                    borderRadius: BorderRadius.circular(99),
                    color: VertexColors.primaria,
                    backgroundColor: VertexColors.borda,
                  ),
                  const SizedBox(height: 6),
                  Text(
                    p == 1
                        ? 'Conferindo o arquivo...'
                        : 'Baixando: ${(p * 100).floor()}% de ${n.megas}',
                    style: t.bodySmall,
                  ),
                ] else ...[
                  Text(
                    _a.erro ??
                        'Baixa ${n.megas}. Você continua conectado à loja.',
                    style: t.bodySmall?.copyWith(
                      color: _a.erro == null ? null : VertexColors.erro,
                    ),
                  ),
                  const SizedBox(height: 10),
                  FilledButton(
                    onPressed: _a.atualizar,
                    child: Text(
                      _a.erro == null ? 'Atualizar' : 'Tentar de novo',
                    ),
                  ),
                ],
              ],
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
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.only(bottom: 16),
          child: AvisoAtualizacao(de: a),
        ),
      ),
    );
  }
  toast(
    context,
    soube
        ? 'Você já está na versão mais nova (${a.instalada}).'
        : 'Não deu para conferir agora. Veja a internet e tente de novo.',
  );
}
