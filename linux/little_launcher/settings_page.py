"""The shape every Settings page shares, with winui-app-kit's page measurements (UI-3)."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .launcher_card import LauncherCard
from .launcher_settings import SettingsRow, text_label

PAGE_WIDTH = 960
PAGE_MARGINS = (36, 12, 36, 36)
CARD_MARGINS = (16, 14, 16, 14)
CARD_GAP = 8
TITLE_PIXELS = 28


def strong_label(text, pixels=14):
    """Semibold text: a page title, a section heading or a product name."""
    label = text_label(text, pixels)
    font = QFont(label.font())
    font.setWeight(QFont.DemiBold)
    label.setFont(font)
    return label


def icon_label(icon, pixels):
    """A decorative picture of a fixed size."""
    label = QLabel()
    label.setPixmap(icon.pixmap(QSize(pixels, pixels)))
    label.setFixedSize(pixels, pixels)
    return label


def card(*rows, spacing=12):
    """A framed card holding widgets one under another."""
    frame = LauncherCard()
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*CARD_MARGINS)
    layout.setSpacing(spacing)
    for row in rows:
        layout.addWidget(row)
    return frame


class SettingsPage(QWidget):
    """A scrolling page: title, optional description, then what the owner adds to ``content``."""

    def __init__(self, title, description=None, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)

        # The body is capped and centred, as a stretched WinUI panel with a maximum width is. The
        # stretch below it keeps content at the top; aligning the content itself would cap it at its
        # preferred height and cut off text that wraps in a narrow window.
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        centred = QHBoxLayout()
        column.addLayout(centred)
        column.addStretch(1)
        body = QWidget()
        body.setMaximumWidth(PAGE_WIDTH)
        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        centred.addWidget(body)
        self.scroll.setWidget(host)

        self.content = QVBoxLayout(body)
        self.content.setContentsMargins(*PAGE_MARGINS)
        self.content.setSpacing(CARD_GAP)
        self.content.addWidget(strong_label(title, TITLE_PIXELS))
        self.content.addSpacing(12 - CARD_GAP)
        if description:
            self.content.addWidget(text_label(description, 14, muted=True))

    def add_section(self, title, first=False):
        """Start a titled group. ``first`` drops the gap above, for a heading right under the title."""
        if not first:
            self.content.addSpacing(16)
        label = strong_label(title)
        label.setContentsMargins(2, 0, 0, 2)
        self.content.addWidget(label)
        return label

    def add_row(self, title, subtitle, control, icon=None):
        """Add one setting in a card of its own and return its SettingsRow."""
        row = SettingsRow(title, subtitle, control, icon=icon)
        self.content.addWidget(card(row))
        return row
