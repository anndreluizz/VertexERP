class Usuario {
  const Usuario({
    required this.id,
    required this.nome,
    required this.email,
    required this.ativo,
    required this.admin,
    this.lojaId,
    this.permissoes = const [],
    this.bloqueios = const [],
  });

  factory Usuario.fromJson(Map<String, dynamic> json) {
    return Usuario(
      id: json['id'] as int,
      nome: json['nome'] as String,
      email: json['email'] as String,
      ativo: json['ativo'] as bool,
      admin: json['admin'] as bool,
      lojaId: json['loja_id'] as int?,
      permissoes: (json['permissoes'] as List?)?.cast<String>() ?? const [],
      bloqueios: (json['bloqueios'] as List?)?.cast<String>() ?? const [],
    );
  }

  final int id;
  final String nome;
  final String email;
  final bool ativo;
  final bool admin;
  // null pra admin sem loja de origem fixa -- ver
  // app/auth/dependencies.resolver_loja_id no backend.
  final int? lojaId;

  // admin ja' vem com o catalogo inteiro (ver User.permissoes no backend)
  final List<String> permissoes;

  /// Ações do dia a dia que o perfil tirou. Servidor antigo não manda
  /// nada: tudo continua liberado, como era antes.
  final List<String> bloqueios;

  bool get podeVender => !bloqueios.contains('vendas.criar');
  bool get podeAbrirCaixa => !bloqueios.contains('caixa.abrir');
  bool get podeReceberFiado => !bloqueios.contains('fiado.receber');
  bool get podeCadastrarCliente => !bloqueios.contains('clientes.cadastrar');
  bool get podeCadastrarProduto => !bloqueios.contains('produtos.cadastrar');

  bool get podeFecharCaixa => admin || permissoes.contains('caixa.fechar');
  bool get podeCancelarVenda => admin || permissoes.contains('vendas.cancelar');
  bool get descontoSemLimite =>
      admin || permissoes.contains('vendas.alterar_preco');
  bool get podeDevolver => admin || permissoes.contains('vendas.devolver');

  /// Sem financeiro.ver = Vendedor: so' as proprias vendas/caixa, sem
  /// Financeiro nem Relatorios (o backend tambem barra).
  bool get financeiro => admin || permissoes.contains('financeiro.ver');

  /// Entrada de estoque pelo app (POST /estoque/movimentos).
  bool get podeAjustarEstoque =>
      admin || permissoes.contains('estoque.ajustar');

  /// Corrigir/excluir lançamento de fiado (PUT/DELETE /fiado/movimentos/{id}).
  bool get podeCorrigirFiado => admin || permissoes.contains('fiado.corrigir');

  String get cargo => admin
      ? 'Administrador'
      : financeiro
      ? 'Gerente'
      : 'Vendedor';
}
