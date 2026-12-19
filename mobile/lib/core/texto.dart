/// Minúsculo e sem acento ("João" -> "joao"): busca e ordem A-Z corretas.
String semAcento(String texto) {
  const de = 'áàâãäéèêëíìîïóòôõöúùûüç';
  const para = 'aaaaaeeeeiiiiooooouuuuc';
  final saida = StringBuffer();
  for (final r in texto.toLowerCase().runes) {
    final ch = String.fromCharCode(r);
    final i = de.indexOf(ch);
    saida.write(i >= 0 ? para[i] : ch);
  }
  return saida.toString();
}

const _ligacoes = {'de', 'da', 'do', 'das', 'dos', 'e', 'com', 'para', 'sem'};

String _palavra(String p, {required bool manterSiglas}) {
  if (p.isEmpty) return p;
  // com digito (75ML, 2X1, 3.L.A) ou ponto: deixa como veio
  if (RegExp(r'[0-9.]').hasMatch(p)) return p;
  // so parte com letra minuscula ja foi digitada de proposito
  if (p != p.toUpperCase()) return p;
  final baixo = p.toLowerCase();
  if (_ligacoes.contains(baixo)) return baixo;
  // produto: sigla curta (ML, EDP, FEM, GG) continua em maiuscula
  if (manterSiglas && p.length <= 3) return p;
  return baixo[0].toUpperCase() + baixo.substring(1);
}

String _formatar(String texto, {required bool manterSiglas}) {
  final palavras = texto.trim().split(RegExp(r'\s+'));
  final saida = <String>[];
  for (var i = 0; i < palavras.length; i++) {
    var p = palavras[i];
    // "(BELE)" -> "(Bele)": tira e recoloca a pontuacao das pontas
    final m = RegExp(r'^([^A-Za-zÀ-ÿ0-9]*)(.*?)([^A-Za-zÀ-ÿ0-9]*)$').firstMatch(p);
    final miolo = m == null ? p : _palavra(m.group(2)!, manterSiglas: manterSiglas);
    final nova = m == null ? miolo : '${m.group(1)}$miolo${m.group(3)}';
    // ligacao no comeco da frase fica com maiuscula
    saida.add(i == 0 && nova.isNotEmpty && _ligacoes.contains(nova.toLowerCase())
        ? nova[0].toUpperCase() + nova.substring(1)
        : nova);
  }
  return saida.join(' ');
}

/// Só pra EXIBIR ("ANDRE LUIS COELHO" -> "Andre Luis Coelho"); o que está
/// gravado no cadastro não muda. Quem já usa minúscula é respeitado.
String nomePessoa(String nome) => _formatar(nome, manterSiglas: false);

/// Produto/categoria: igual, mas siglas de até 3 letras ficam em maiúscula
/// ("AURA EDP FEM 75ML" -> "Aura EDP FEM 75ML").
String nomeProduto(String nome) => _formatar(nome, manterSiglas: true);
