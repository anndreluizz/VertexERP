import '../core/formatadores.dart';

/// Planos vendidos pelo servidor de licenças (backend/app/schemas/licenca.py).
enum Plano {
  mensal('MENSAL', 'Mensal'),
  anual('ANUAL', 'Anual'),

  /// Um ano em 12x no cartão: é uma compra só, não se renova.
  parcelado('PARCELADO', 'Anual em 12x');

  const Plano(this.codigo, this.nome);

  final String codigo;
  final String nome;

  static Plano? de(Object? codigo) =>
      values.where((p) => p.codigo == codigo).firstOrNull;
}

enum Tom { bom, neutro, atencao, ruim }

/// Situação da mensalidade do Vertex -- GET /licenca/. Mesmas regras e
/// textos de frontend/telas/assinatura.py: mudou lá, muda aqui.
class Assinatura {
  const Assinatura({
    required this.situacao,
    this.plano,
    this.renova,
    this.venceEm,
    this.aviso,
  });

  factory Assinatura.fromJson(Map<String, dynamic> json) => Assinatura(
    situacao: json['situacao'] as String? ?? '',
    plano: Plano.de(json['plano']),
    renova: Plano.de(json['renova']),
    venceEm: DateTime.tryParse('${json['vence_em']}'),
    aviso: json['aviso'] as String?,
  );

  final String situacao;

  /// O que está pago; null no período grátis.
  final Plano? plano;

  /// O da próxima cobrança; null se ainda não assinou ou se cancelou.
  final Plano? renova;
  final DateTime? venceEm;
  final String? aviso;

  bool get emDia => situacao == 'ATIVA';
  bool get temMensalidade =>
      const {'TESTE', 'ATIVA', 'ATRASADA', 'LIMITADA'}.contains(situacao);

  String get vence => venceEm == null ? '—' : formatarData(venceEm!);

  int? _diasAte(DateTime? hoje) {
    if (venceEm == null) return null;
    final h = hoje ?? DateTime.now();
    // em UTC: horário de verão não come um dia da conta
    return DateTime.utc(
      venceEm!.year,
      venceEm!.month,
      venceEm!.day,
    ).difference(DateTime.utc(h.year, h.month, h.day)).inDays;
  }

  ({String selo, Tom tom, String titulo, String detalhe}) resumo({
    DateTime? hoje,
  }) {
    final nome = plano == null ? null : 'Plano ${plano!.nome.toLowerCase()}';
    final proximo = renova?.nome.toLowerCase();
    switch (situacao) {
      case 'TESTE':
        final dias = _diasAte(hoje);
        return (
          selo: 'Período grátis',
          tom: Tom.neutro,
          titulo: dias == null
              ? 'Você está no período grátis'
              : dias <= 0
              ? 'Hoje é o último dia grátis'
              : dias == 1
              ? 'Falta 1 dia grátis'
              : 'Faltam $dias dias grátis',
          detalhe: renova == null
              ? 'O Vertex completo é seu até $vence. Se assinar antes, os '
                    'dias que faltam continuam valendo.'
              : 'Você já escolheu o plano $proximo. É grátis até $vence, e '
                    'dá para pagar antes sem perder dias.',
        );
      case 'ATIVA' when renova == null && plano == Plano.parcelado:
        return (
          selo: 'Em dia',
          tom: Tom.bom,
          titulo: nome!,
          detalhe:
              'Pago até $vence. Não renova sozinho: perto do fim, escolha '
              'de novo.',
        );
      case 'ATIVA' when renova == null:
        return (
          selo: 'Cancelada',
          tom: Tom.atencao,
          titulo: nome ?? 'Assinatura cancelada',
          detalhe:
              'Você usa tudo normalmente até $vence, sem nova cobrança. '
              'Para continuar depois, escolha um plano.',
        );
      case 'ATIVA':
        return (
          selo: 'Em dia',
          tom: Tom.bom,
          titulo: nome ?? 'Assinatura ativa',
          detalhe: renova == plano
              ? 'Pago até $vence. Obrigado por usar o Vertex!'
              : 'Pago até $vence. Depois disso, começa o plano $proximo.',
        );
      case 'ATRASADA':
        return (
          selo: 'Vencida',
          tom: Tom.atencao,
          titulo: nome ?? 'Seu período grátis terminou',
          detalhe: aviso ?? '',
        );
      case 'LIMITADA':
        return (
          selo: 'Vendas bloqueadas',
          tom: Tom.ruim,
          titulo: 'Pague para voltar a vender',
          detalhe:
              '${plano == null ? 'O período grátis terminou' : 'A mensalidade venceu'} '
              'em $vence. Seus dados estão guardados, e consultas, '
              'recebimentos e relatórios continuam liberados.',
        );
      case 'ISENTA':
        return (
          selo: 'Acesso vitalício',
          tom: Tom.bom,
          titulo: 'Tudo liberado, para sempre',
          detalhe: 'Esta loja não tem mensalidade.',
        );
      default:
        return (
          selo: 'Sem cobrança',
          tom: Tom.neutro,
          titulo: 'Esta loja não tem mensalidade',
          detalhe: '',
        );
    }
  }

  /// Escolher [p] muda a assinatura que já existe, em vez de criar outra.
  bool ehTroca(Plano p) => renova != null && renova != p;

  /// O que o botão de [p] faz; null quando não há nada a fazer com ele.
  String? acao(Plano p, {DateTime? hoje}) {
    if (renova == p) {
      return emDia ? 'Adiantar a próxima fatura' : 'Pagar agora';
    }
    if (ehTroca(p)) {
      return emDia && plano == p ? 'Continuar neste' : 'Trocar para este';
    }
    if (plano == p) {
      if (!emDia) return 'Pagar agora';
      if (p != Plano.parcelado) return 'Reativar';
      return (_diasAte(hoje) ?? 0) <= 30 ? 'Renovar' : null;
    }
    return 'Assinar';
  }

  /// Entrou um pagamento entre [antes] e agora.
  bool pagouDepoisDe(Assinatura antes) =>
      emDia &&
      (!antes.emDia || plano != antes.plano || venceEm != antes.venceEm);
}

class PrecosPlanos {
  const PrecosPlanos({required this.mensal, required this.anual, this.parcela});

  factory PrecosPlanos.fromJson(Map<String, dynamic> json) => PrecosPlanos(
    mensal: (json['mensal'] as num).toDouble(),
    anual: (json['anual'] as num).toDouble(),
    parcela: (json['parcela'] as num?)?.toDouble(),
  );

  final double mensal;
  final double anual;

  /// Cada uma das 12; null quando o servidor não oferece o parcelado.
  final double? parcela;

  List<Plano> get planos => [
    Plano.mensal,
    Plano.anual,
    if ((parcela ?? 0) > 0) Plano.parcelado,
  ];

  String preco(Plano p) => switch (p) {
    Plano.mensal => '${formatarMoeda(mensal)} por mês',
    Plano.anual => '${formatarMoeda(anual)} por ano',
    Plano.parcelado => '12x de ${formatarMoeda(parcela!)}',
  };

  String detalhe(Plano p) => switch (p) {
    Plano.mensal => 'Pix, boleto ou cartão. Cancele quando quiser.',
    Plano.anual =>
      'Pix, boleto ou cartão.'
          '${mensal * 12 > anual ? ' Economize ${formatarMoeda(mensal * 12 - anual)} no ano.' : ''}',
    Plano.parcelado =>
      'No cartão, total de ${formatarMoeda(parcela! * 12)}. Não renova '
          'sozinho.',
  };
}
