import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/vendas/venda_acoes.dart';
import 'package:mobile/models/cliente.dart';
import 'package:mobile/models/usuario.dart';
import 'package:mobile/models/venda.dart';

Venda _venda({String forma = 'DINHEIRO', int? cliente}) => Venda.fromJson({
  'id': 7,
  'cliente_id': cliente,
  'data': '2026-12-29T10:00:00',
  'valor_total': 54.0,
  'desconto': 6.0,
  'status': 'FINALIZADA',
  'forma_pagamento': forma,
  'itens': [
    {
      'id': 1,
      'produto_id': 10,
      'quantidade': 2,
      'valor_unitario': 20.0,
      'subtotal': 40.0,
    },
    {
      'id': 2,
      'produto_id': 11,
      'quantidade': 0.347,
      'valor_unitario': 57.64,
      'subtotal': 20.0,
    },
  ],
});

Usuario _usuario(Map<String, dynamic> extra) => Usuario.fromJson({
  'id': 1,
  'nome': 'x',
  'email': 'x@x',
  'ativo': true,
  'admin': false,
  ...extra,
});

void main() {
  test('desconta o que já voltou, sem sobra de arredondamento', () {
    final r = restantesParaDevolver(_venda(), [
      {
        'itens': [
          {'item_venda_id': 1, 'quantidade': 1},
          {'item_venda_id': 2, 'quantidade': 0.2},
        ],
      },
      {
        'itens': [
          {'item_venda_id': 1, 'quantidade': 1},
        ],
      },
    ]);
    expect(r, {1: 0, 2: 0.147});
  });

  test('valor da devolução rateia o desconto da venda', () {
    expect(valorDevolucao(_venda(), {1: 1}), 18.0);
    expect(valorDevolucao(_venda(), {}), 0);
  });

  test('fiada só quando tem cliente e parte a prazo', () {
    expect(vendaFiada(_venda(forma: 'PRAZO', cliente: 3)), isTrue);
    expect(vendaFiada(_venda(cliente: 3)), isFalse);
  });

  test('servidor antigo, sem bloqueios: o dia a dia segue liberado', () {
    final u = _usuario({'permissoes': <String>[]});
    expect(u.podeVender && u.podeAbrirCaixa && u.podeReceberFiado, isTrue);
    expect(u.podeCancelarVenda || u.podeDevolver, isFalse);
  });

  test('perfil tira vender e dá cancelar', () {
    final u = _usuario({
      'permissoes': ['vendas.cancelar'],
      'bloqueios': ['vendas.criar'],
    });
    expect(u.podeVender, isFalse);
    expect(u.podeCancelarVenda, isTrue);
  });

  test('cliente negativado vem marcado do servidor', () {
    final json = {
      'id': 1,
      'nome': 'Ana',
      'ativo': true,
      'criado_em': '2026-01-01T00:00:00',
    };
    expect(Cliente.fromJson(json).negativado, isFalse);
    expect(Cliente.fromJson({...json, 'negativado': true}).negativado, isTrue);
  });
}
