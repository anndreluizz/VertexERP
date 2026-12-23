"""Termos de uso e Politica de privacidade: textos no pacote e links."""
import re
from pathlib import Path
from unittest import mock

import pytest

from telas import suporte, termos
from telas.termos import TITULOS, DialogoTermos, rotulo_com_links


@pytest.mark.parametrize("qual", list(TITULOS))
def test_texto_abre_e_traz_o_contato_do_suporte(qual):
    janela = DialogoTermos(qual)
    texto = janela.texto.text()
    assert "Atualizado em" in texto and suporte._numero_legivel() in texto


def test_links_da_frase_abrem_cada_texto():
    lbl = rotulo_com_links("Leia os ", None)
    assert re.findall(r"href='(\w+)'", lbl.text()) == ["termos", "privacidade"]
    with mock.patch.object(termos, "DialogoTermos") as janela:
        lbl.linkActivated.emit("privacidade")
    janela.assert_called_once_with("privacidade", None)


def test_login_e_cadastro_mostram_os_links():
    telas = Path(termos.__file__).parent
    for arquivo in ("login.py", "cadastro_inicial.py"):
        assert "rotulo_com_links(" in (telas / arquivo).read_text(encoding="utf-8")
