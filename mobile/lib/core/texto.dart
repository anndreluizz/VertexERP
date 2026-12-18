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
