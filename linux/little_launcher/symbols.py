"""The app's own one-colour icons, drawn in its text colour (UI-16).

Windows takes these pictures from a font that may not be shipped, so `linux/resources/symbols/` has a
drawing of each. Icons of the user's applications and launchers are not symbols and keep their colours.
A custom QIconEngine would follow the colours by itself, but Qt for Python crashes with one.
"""
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from .launcher_card import surface_colors

SYMBOLS = Path(__file__).resolve().parents[1] / 'resources' / 'symbols'
_SIZES = (12, 16, 20, 24, 28, 32)
_NAME = 'symbolName'
_TEXT_GAP = 4  # Added between a button's icon and its text; Qt's own gap is narrower than on Windows.


def symbol_icon(name, gap=0) -> QIcon:
    """The drawing with this file name, in the text colour and dimmed when disabled.

    ``gap`` leaves that many empty pixels to its right.
    """
    colors = surface_colors()
    icon = QIcon()
    for size in _SIZES:
        icon.addPixmap(_drawn(name, size, colors.text, gap))
        icon.addPixmap(_drawn(name, size, colors.disabled, gap), QIcon.Disabled)
    return icon


def show_symbol(target, name):
    """Give a button, menu action or label this icon, and keep it readable when the colours change.

    A label shows it in the label's own size, so set that first.
    """
    target.setProperty(_NAME, name)
    _apply(target)


def refresh_symbols():
    """Draw every icon given by show_symbol again, in the current colours."""
    for widget in QApplication.allWidgets():
        for target in (widget, *widget.actions()):
            if target.property(_NAME):
                _apply(target)


def _apply(target):
    name = target.property(_NAME)
    if isinstance(target, QLabel):
        target.setPixmap(symbol_icon(name).pixmap(target.size()))
    elif isinstance(target, QPushButton) and target.text():
        target.setIconSize(QSize(16 + _TEXT_GAP, 16))
        target.setIcon(symbol_icon(name, _TEXT_GAP))
    else:
        target.setIcon(symbol_icon(name))


def _drawn(name, size, color: QColor, gap) -> QPixmap:
    """One size of the drawing, sharp on the screen's scale."""
    ratio = QApplication.primaryScreen().devicePixelRatio()
    pixels = round(size * ratio)
    source = (SYMBOLS / f'{name}.svg').read_text(encoding='utf-8').replace('currentColor', color.name())
    buffer = QBuffer()
    buffer.setData(QByteArray(source.encode()))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, b'svg')
    reader.setScaledSize(QSize(pixels, pixels))

    picture = QPixmap(pixels + round(gap * ratio), pixels)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.drawImage(0, 0, reader.read())
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture
