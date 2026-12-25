"""An on/off switch like the one Windows uses for every setting."""
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QCheckBox

from .launcher_card import paint_surface, surface_colors

TRACK = QSize(40, 20)
_KNOB_RADIUS = 6
_MARGIN = 3  # Room for the keyboard focus outline.
_GAP = 10


class ToggleSwitch(QCheckBox):
    """A check box drawn as a switch, so the keyboard and screen readers treat it as usual.

    Optional text stands to the right of the switch.
    """

    def sizeHint(self):
        width, height = TRACK.width() + 2 * _MARGIN, TRACK.height() + 2 * _MARGIN
        if self.text():
            metrics = QFontMetrics(self.font())
            width += _GAP + metrics.size(Qt.TextShowMnemonic, self.text()).width()
            height = max(height, metrics.height())
        return QSize(width, height)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, position):
        return self.rect().contains(position)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = surface_colors()
        track = QRect(_MARGIN, (self.height() - TRACK.height()) // 2, TRACK.width(), TRACK.height())
        self._paint_track(painter, track, colors)

        if self.hasFocus() and self.window().testAttribute(Qt.WA_KeyboardFocusChange):
            outline = track.adjusted(-_MARGIN, -_MARGIN, _MARGIN, _MARGIN)
            paint_surface(painter, outline, outline.height() / 2 - 1, edge=colors.text, width=2)
        if self.text():
            painter.setPen(colors.text if self.isEnabled() else colors.disabled)
            area = self.rect().adjusted(track.right() + 1 + _GAP, 0, 0, 0)
            painter.drawText(area, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextShowMnemonic, self.text())

    def _paint_track(self, painter, track, colors):
        """On is filled with the accent; off is an outline, because a fill alone would look like a button."""
        on, radius = self.isChecked(), track.height() / 2
        line = colors.secondary if self.isEnabled() else colors.disabled
        if on:
            paint_surface(painter, track, radius, colors.accent if self.isEnabled() else colors.disabled)
        else:
            paint_surface(painter, track, radius, colors.control if self.underMouse() else colors.field, line)

        x = track.right() + 1 - radius if on else track.left() + radius
        size = _KNOB_RADIUS + (1 if self.underMouse() and self.isEnabled() else 0)
        knob = QRectF(-size, -size, 2 * size, 2 * size).translated(QPointF(x, track.top() + radius))
        paint_surface(painter, knob, size, (colors.on_accent if self.isEnabled() else colors.window) if on else line)
