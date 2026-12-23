"""A logo do Vertex, num lugar so': quadrado azul com o "V" de ponta redonda
e o ponto no meio. Usada na barra, no login e nos icones do Windows e do
celular (scripts/gerar_marca.py)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

LADO = 34  # medidas do desenho original


def desenhar_marca(p, area, fundo, cor="#FFFFFF", raio=10, traco=3.2):
    """Pinta a marca dentro de `area` (QRectF quadrado). fundo=None: so' o V."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(area.topLeft())
    p.scale(area.width() / LADO, area.height() / LADO)
    if fundo is not None:
        caminho = QPainterPath()
        caminho.addRoundedRect(QRectF(0, 0, LADO, LADO), raio, raio)
        p.fillPath(caminho, QColor(fundo))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(cor), traco, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    v = QPainterPath()
    v.moveTo(9.5, 9.5)
    v.lineTo(17, 24)
    v.lineTo(24.5, 9.5)
    p.drawPath(v)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(cor))
    p.drawEllipse(QPointF(17, 9), 2, 2)
    p.restore()
