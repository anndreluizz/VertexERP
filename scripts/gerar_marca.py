"""Gera todos os icones do Vertex (Windows, app do celular e web) a partir do
desenho em frontend/design/marca.py. Rodar so' quando a logo mudar:
    .venv/Scripts/python.exe scripts/gerar_marca.py"""
import io
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "frontend"))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from design.marca import desenhar_marca  # noqa: E402

AZUL = "#1D5FD1"
RES = RAIZ / "mobile/android/app/src/main/res"
WEB = RAIZ / "mobile/web"


def marca(lado, fundo=AZUL, raio=10, escala=1.0, traco=3.2):
    imagem = QImage(lado, lado, QImage.Format_ARGB32)
    imagem.fill(Qt.transparent)
    p = QPainter(imagem)
    if fundo and escala != 1.0:
        p.fillRect(imagem.rect(), fundo)
        fundo = None
    t = lado * escala
    desenhar_marca(p, QRectF((lado - t) / 2, (lado - t) / 2, t, t), fundo, raio=raio, traco=traco)
    p.end()
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    imagem.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def main():
    app = QGuiApplication([])  # noqa: F841
    # nos tamanhos pequenos o traco engrossa, senao o V some na barra de tarefas
    tamanhos = [marca(n, traco=4.2 if n <= 32 else 3.2) for n in (16, 24, 32, 48, 64, 128, 256)]
    for destino in ("icone.ico", "frontend/assets/icone.ico"):
        tamanhos[-1].save(RAIZ / destino, sizes=[i.size for i in tamanhos], append_images=tamanhos[:-1])
    for pasta, n in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
        marca(n).save(RES / f"mipmap-{pasta}/ic_launcher.png")
        # o Android corta as bordas: o V fica na area segura do meio
        marca(n * 108 // 48, fundo=None, escala=0.62).save(RES / f"mipmap-{pasta}/ic_launcher_foreground.png")
    marca(32, traco=4.2).save(WEB / "favicon.png")
    for n in (192, 512):
        marca(n).save(WEB / f"icons/Icon-{n}.png")
        marca(n, escala=0.8).save(WEB / f"icons/Icon-maskable-{n}.png")


if __name__ == "__main__":
    main()
