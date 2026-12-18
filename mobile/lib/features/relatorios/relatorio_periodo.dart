/// Período dos relatórios: Hoje, 7 dias, 15 dias ou um mês (com ‹ › para
/// meses anteriores). Igual ao protótipo.
enum TipoPeriodo { hoje, seteDias, quinzeDias, mes }

class PeriodoRel {
  const PeriodoRel(this.tipo, {this.mesesAtras = 0});

  final TipoPeriodo tipo;

  /// Só vale para [TipoPeriodo.mes]: 0 = mês atual, 1 = mês passado...
  final int mesesAtras;

  static DateTime _hoje() {
    final a = DateTime.now();
    return DateTime(a.year, a.month, a.day);
  }

  DateTime get inicio {
    final hoje = _hoje();
    return switch (tipo) {
      TipoPeriodo.hoje => hoje,
      TipoPeriodo.seteDias => hoje.subtract(const Duration(days: 6)),
      TipoPeriodo.quinzeDias => hoje.subtract(const Duration(days: 14)),
      TipoPeriodo.mes => DateTime(hoje.year, hoje.month - mesesAtras),
    };
  }

  DateTime get fim {
    final hoje = _hoje();
    if (tipo != TipoPeriodo.mes || mesesAtras == 0) return hoje;
    return DateTime(hoje.year, hoje.month - mesesAtras + 1, 0); // último dia
  }

  bool contem(DateTime d) {
    final dia = DateTime(d.year, d.month, d.day);
    return !dia.isBefore(inicio) && !dia.isAfter(fim);
  }

  String get rotulo {
    const meses = [
      'janeiro',
      'fevereiro',
      'março',
      'abril',
      'maio',
      'junho',
      'julho',
      'agosto',
      'setembro',
      'outubro',
      'novembro',
      'dezembro',
    ];
    return switch (tipo) {
      TipoPeriodo.hoje => 'Hoje',
      TipoPeriodo.seteDias => 'Últimos 7 dias',
      TipoPeriodo.quinzeDias => 'Últimos 15 dias',
      TipoPeriodo.mes => '${meses[inicio.month - 1]} de ${inicio.year}',
    };
  }
}
