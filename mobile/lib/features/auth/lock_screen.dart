import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/sessao_controller.dart';
import '../../theme/vertex_colors.dart';

/// Mostrado ao abrir o app com uma sessao lembrada ("Manter conectado"):
/// entra direto, sem pedir biometria/PIN do aparelho (a protecao e o
/// login por e-mail e senha). Se faltar conexao, a sessao continua
/// guardada e o botao tenta de novo.
class LockScreen extends ConsumerStatefulWidget {
  const LockScreen({super.key});

  @override
  ConsumerState<LockScreen> createState() => _LockScreenState();
}

class _LockScreenState extends ConsumerState<LockScreen> {
  bool _entrando = false;
  String? _aviso;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _entrar());
  }

  /// Busca os dados da conta. Se ainda estiver nesta tela depois
  /// (sessao recusada leva pro login), foi falta de conexao.
  Future<void> _entrar() async {
    if (_entrando) return;
    setState(() {
      _entrando = true;
      _aviso = null;
    });

    final ok = await ref
        .read(sessaoControllerProvider.notifier)
        .desbloquearComBiometria();
    if (!mounted) return;

    final aindaTravado =
        ref.read(sessaoControllerProvider).status == StatusSessao.bloqueado;
    setState(() {
      _entrando = false;
      if (!ok && aindaTravado) {
        _aviso =
            'Sem conexão com o servidor. Verifique a internet e toque em '
            'Tentar de novo.';
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final nomeLoja = ref.watch(
      sessaoControllerProvider.select((s) => s.nomeLoja),
    );

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 32),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  nomeLoja ?? 'Vertex ERP',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 24),
                if (_entrando) const CircularProgressIndicator(),
                if (_aviso != null) ...[
                  Text(
                    _aviso!,
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: VertexColors.alerta,
                      fontSize: 13.5,
                    ),
                  ),
                  const SizedBox(height: 24),
                  ElevatedButton(
                    onPressed: _entrando ? null : _entrar,
                    child: const Text('Tentar de novo'),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: () => ref
                        .read(sessaoControllerProvider.notifier)
                        .recusarBiometria(),
                    child: const Text('Entrar com e-mail e senha'),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
