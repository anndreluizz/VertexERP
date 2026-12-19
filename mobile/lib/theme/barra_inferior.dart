import 'package:flutter/material.dart';

import '../core/abas.dart';
import 'animacoes.dart';
import 'esmagar_esticar.dart';
import 'sombras.dart';
import 'vertex_colors.dart';

/// Barra de baixo do app: Início · Clientes · Vender (botão redondo no
/// meio) · Estoque · Menu. O "Menu" não é aba: abre o menu lateral e
/// mostra o selo de notificações.
class BarraInferior extends StatelessWidget {
  const BarraInferior({
    super.key,
    required this.selecionada,
    required this.aoSelecionar,
    required this.aoMenu,
    this.naoLidas = 0,
    this.posicao,
  });

  final int selecionada;

  /// Posicao fracionaria (acompanha o arrasto das paginas); null = [selecionada].
  final double? posicao;
  final ValueChanged<int> aoSelecionar;
  final VoidCallback aoMenu;
  final int naoLidas;

  @override
  Widget build(BuildContext context) {
    final pos = posicao ?? selecionada.toDouble();
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      child: SafeArea(
        top: false,
        child: Container(
          height: 64,
          decoration: BoxDecoration(
            color: VertexColors.card,
            borderRadius: BorderRadius.circular(32),
            border: Border.all(color: VertexColors.borda),
            boxShadow: VertexSombra.suave,
          ),
          child: Stack(
            children: [
              // indicador que desliza de aba em aba
              Align(
                alignment: Alignment((pos.clamp(0, 3) / 4) * 2 - 1, 0),
                child: FractionallySizedBox(
                  widthFactor: 1 / 5,
                  heightFactor: 0.78,
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      color: VertexColors.primaria.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(26),
                    ),
                  ),
                ),
              ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  _Item(
                    rotulo: 'Início',
                    icone: Icons.home_outlined,
                    ativo: selecionada == abaInicio,
                    aoTocar: () => aoSelecionar(abaInicio),
                  ),
                  _Item(
                    rotulo: 'Clientes',
                    icone: Icons.people_outline_outlined,
                    ativo: selecionada == abaClientes,
                    aoTocar: () => aoSelecionar(abaClientes),
                  ),
                  _BotaoVender(
                    ativo: selecionada == abaVender,
                    aoTocar: () => aoSelecionar(abaVender),
                  ),
                  _Item(
                    rotulo: 'Estoque',
                    icone: Icons.inventory_2_outlined,
                    ativo: selecionada == abaEstoque,
                    aoTocar: () => aoSelecionar(abaEstoque),
                  ),
                  _Item(
                    rotulo: 'Menu',
                    icone: Icons.menu_outlined,
                    ativo: false,
                    aoTocar: aoMenu,
                    selo: naoLidas,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Item extends StatelessWidget {
  const _Item({
    required this.rotulo,
    required this.icone,
    required this.ativo,
    required this.aoTocar,
    this.selo = 0,
  });

  final String rotulo;
  final IconData icone;
  final bool ativo;
  final VoidCallback aoTocar;
  final int selo;

  @override
  Widget build(BuildContext context) {
    final cor = ativo ? VertexColors.primaria : VertexColors.textoSecundario;

    return Expanded(
      child: Semantics(
        button: true,
        selected: ativo,
        label: rotulo,
        excludeSemantics: true,
        child: InkWell(
          onTap: aoTocar,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Badge(
                isLabelVisible: selo > 0,
                label: Text(selo > 99 ? '99+' : '$selo'),
                child: EsmagarEsticar(
                  child: AnimatedScale(
                    scale: ativo ? 1.15 : 1,
                    duration: movimentoReduzido(context)
                        ? Duration.zero
                        : const Duration(milliseconds: 180),
                    curve: Curves.easeOutBack,
                    child: Icon(icone, size: 24, color: cor),
                  ),
                ),
              ),
              const SizedBox(height: 2),
              Text(
                rotulo,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: ativo ? FontWeight.w700 : FontWeight.w500,
                  color: cor,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// O botão redondo do meio: sobe acima da barra, é o atalho mais usado.
class _BotaoVender extends StatelessWidget {
  const _BotaoVender({required this.ativo, required this.aoTocar});

  final bool ativo;
  final VoidCallback aoTocar;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Semantics(
        button: true,
        selected: ativo,
        label: 'Vender',
        excludeSemantics: true,
        child: InkWell(
          onTap: aoTocar,
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              // Mesma coluna dos outros itens (vão de 24 no lugar do ícone),
              // assim o rótulo "Vender" fica na mesma linha dos demais.
              Positioned.fill(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const SizedBox(height: 24),
                    const SizedBox(height: 2),
                    Text(
                      'Vender',
                      maxLines: 1,
                      style: TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w700,
                        color: VertexColors.primaria,
                      ),
                    ),
                  ],
                ),
              ),
              Positioned(
                top: -14,
                left: 0,
                right: 0,
                child: Center(
                  child: Container(
                    width: 52,
                    height: 52,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: ativo
                          ? VertexColors.primariaHover
                          : VertexColors.primaria,
                      boxShadow: [
                        BoxShadow(
                          color: VertexColors.primaria.withValues(alpha: 0.35),
                          blurRadius: 10,
                          offset: const Offset(0, 4),
                        ),
                      ],
                    ),
                    child: const EsmagarEsticar(
                      child: Icon(
                        Icons.shopping_cart_outlined,
                        color: Colors.white,
                        size: 26,
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
