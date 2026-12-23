"""Janela de ajuda e suporte: perguntas, busca e contato."""
from unittest import mock
from urllib.parse import unquote

import pytest

from telas import suporte
from telas.suporte import DialogoSuporte


def _visiveis(janela):
    return [i.botao.text() for i in janela.itens if not i.isHidden()]


def test_clicar_abre_uma_resposta_por_vez():
    janela = DialogoSuporte()
    a, b = janela.itens[:2]
    assert a.lbl_resposta.isHidden()
    a.botao.click()
    assert not a.lbl_resposta.isHidden()
    b.botao.click()
    assert a.lbl_resposta.isHidden() and not b.lbl_resposta.isHidden()
    b.botao.click()
    assert b.lbl_resposta.isHidden()


def test_busca_sem_acento_e_sem_resultado():
    janela = DialogoSuporte()
    janela.campo.setText("DEVOLUCAO")
    assert _visiveis(janela) == ["Como faço troca ou devolução?"]
    assert janela.grupos["Produtos"][0].isHidden() and janela.lbl_vazio.isHidden()
    janela.campo.setText("xyzxyz")
    assert _visiveis(janela) == [] and not janela.lbl_vazio.isHidden()
    janela.campo.clear()
    assert len(_visiveis(janela)) == len(suporte.PERGUNTAS)


def test_assinatura_so_aparece_quando_tem_cobranca():
    assert "Assinatura" not in DialogoSuporte().grupos
    assert "Assinatura" in DialogoSuporte(cobranca=True).grupos


def test_login_ja_abre_na_resposta_da_senha():
    janela = DialogoSuporte(busca="esqueci senha")
    assert _visiveis(janela) == ["Esqueci minha senha. E agora?"]
    assert not next(i for i in janela.itens if not i.isHidden()).lbl_resposta.isHidden()


@pytest.mark.parametrize("numero", ["", "5511900000000"])
def test_contato_so_com_numero_configurado(numero):
    with mock.patch.object(suporte, "WHATSAPP", numero), \
         mock.patch.object(suporte.QDesktopServices, "openUrl") as abrir:
        janela = DialogoSuporte("Loja Exemplo", "abc-1")
        assert janela.bt_whatsapp.isHidden() is (not numero)
        if numero:
            janela.bt_whatsapp.click()
            url = unquote(abrir.call_args[0][0].toString())
            assert url.startswith("https://wa.me/5511900000000?text=")
            assert "Loja: Loja Exemplo" in url and "Código da loja: abc-1" in url
