/// Índices das abas da barra de baixo (HomeShell). Fonte única: quem
/// precisa levar o usuário para uma aba usa estes nomes, nunca o número.
const int abaInicio = 0;
const int abaClientes = 1;
const int abaVender = 2;
const int abaEstoque = 3;
const int abaMais = 4;

/// Um índice guardado de antes (ex.: o 4 da barra antiga) nunca sai da
/// barra nova.
int abaValida(int indice) => indice.clamp(0, abaMais);
