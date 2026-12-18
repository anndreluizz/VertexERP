import 'package:flutter/material.dart';

/// TOAST: aviso rapido que some sozinho (2,5 s) e nao bloqueia nada.
/// Pra "salvo", "copiado", "erro de rede". Quem precisa de tempo pra agir
/// (Desfazer) usa SnackBar com action e duracao maior.
void toast(BuildContext context, String texto) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(texto),
        duration: const Duration(milliseconds: 2500),
      ),
    );
}

/// MODAL: pausa tudo ate o usuario decidir. So' pra decisao que muda ou
/// apaga algo. Devolve true se confirmou. O botao de confirmar diz o que
/// faz ("Excluir", "Fechar caixa"), nunca "OK".
Future<bool> confirmarModal(
  BuildContext context, {
  required String titulo,
  required String texto,
  required String rotuloConfirmar,
}) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(titulo),
      content: Text(texto),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(rotuloConfirmar),
        ),
      ],
    ),
  );
  return ok ?? false;
}
