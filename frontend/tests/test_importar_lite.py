"""Dialogo que traz os dados do Vertex Lite (sem o QFileDialog de verdade)."""
from unittest import mock

from telas.importar_lite import ImportarLiteDialog

RESUMO = {
    "loja": "Mercadinho <b>X</b>", "produtos_novos": 12, "produtos_existentes": 1,
    "clientes_novos": 3, "clientes_existentes": 0, "fiado_clientes": 1,
    "fiado_total": 32.5, "contas_novas": 0, "contas_total": 0,
    "avisos": ["Queijo: confira a unidade."],
}


def test_resumo_mostra_avisos_e_confirma(esperar_threads):
    dialogo = ImportarLiteDialog()
    dialogo._conteudo = b"arquivo"
    dialogo._ao_conferir(RESUMO)

    assert dialogo.paginas.currentWidget() is dialogo.pagina_resumo
    assert "Queijo" in dialogo.lbl_avisos.text()
    assert dialogo.bt_confirmar.isEnabled()

    with mock.patch("telas.importar_lite.importar_lite", return_value=RESUMO) as enviar, \
            mock.patch("telas.importar_lite.Mensagem.sucesso") as sucesso:
        dialogo._confirmar()
        esperar_threads(dialogo)

    enviar.assert_called_once_with(b"arquivo")
    assert "12 produtos" in sucesso.call_args[0][1]


def test_arquivo_ja_trazido_nao_deixa_confirmar():
    dialogo = ImportarLiteDialog()
    dialogo._ao_conferir({**RESUMO, "produtos_novos": 0, "clientes_novos": 0,
                          "fiado_clientes": 0, "avisos": []})
    assert not dialogo.bt_confirmar.isEnabled()


def test_erro_volta_a_liberar_o_botao():
    dialogo = ImportarLiteDialog()
    dialogo._ao_conferir(RESUMO)
    dialogo.bt_confirmar.setEnabled(False)
    with mock.patch("telas.importar_lite.Mensagem.erro") as erro:
        dialogo._ao_falhar("sem rede")
    assert dialogo.bt_confirmar.isEnabled()
    assert "Nada foi gravado" in erro.call_args[0][1]
