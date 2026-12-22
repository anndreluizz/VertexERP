/// Espelha backend/app/schemas/produto.py::ProdutoResponse.
class Produto {
  const Produto({
    required this.id,
    required this.codigo,
    required this.nome,
    required this.categoria,
    required this.precoVenda,
    required this.estoque,
    required this.estoqueMinimo,
    required this.ativo,
    this.temFoto = false,
    double? precoEfetivo,
  }) : precoEfetivo = precoEfetivo ?? precoVenda;

  factory Produto.fromJson(Map<String, dynamic> json) {
    return Produto(
      id: json['id'] as int,
      codigo: json['codigo'] as String,
      nome: json['nome'] as String,
      categoria: json['categoria'] as String?,
      precoVenda: (json['preco_venda'] as num).toDouble(),
      estoque: json['estoque'] as num,
      estoqueMinimo: json['estoque_minimo'] as num,
      ativo: json['ativo'] as bool,
      temFoto: json['tem_foto'] as bool? ?? false,
      precoEfetivo: (json['preco_efetivo'] as num?)?.toDouble(),
    );
  }

  final int id;
  final String codigo;
  final String nome;
  final String? categoria;
  final double precoVenda;

  /// Preco de hoje (considera promocao): o servidor so aceita vender por ele.
  final double precoEfetivo;
  final num estoque;
  final num estoqueMinimo;
  final bool ativo;

  final bool temFoto;

  bool get semEstoque => estoque <= 0;
  bool get estoqueBaixo => !semEstoque && estoque <= estoqueMinimo;
}
