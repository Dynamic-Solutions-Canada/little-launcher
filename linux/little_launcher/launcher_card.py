"""Windows-reference cards and their clickable rows, painted in the desktop's own colours.

A card stands out by its fill. The light theme adds the very faint edge that Windows has there too. `app_style.py` uses the same colours for buttons, fields and menus.
"""
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QFrame, QSizePolicy, QStyle, QStyleOptionToolButton, QToolButton, QWidget


CARD_RADIUS = 6
ROW_RADIUS = 4
FLOATING_RADIUS = 8  # A flyout, and the toolbar that floats beside it.


def mix(one: QColor, other: QColor, share: float) -> QColor:
    """The colour that lies ``share`` (0 to 1) of the way from ``one`` to ``other``."""
    first, second = one.getRgbF()[:3], other.getRgbF()[:3]
    return QColor.fromRgbF(*(a + (b - a) * share for a, b in zip(first, second)))


def _luminance(color: QColor) -> float:
    """WCAG relative luminance, 0 for black to 1 for white."""
    red, green, blue = (part / 12.92 if part <= .04045 else ((part + .055) / 1.055) ** 2.4
                        for part in color.getRgbF()[:3])
    return .2126 * red + .7152 * green + .0722 * blue


def readable_on(color: QColor) -> QColor:
    """Black or white, whichever contrasts more with ``color``.

    A desktop's own pairing can be hard to read: KDE puts white on its light blue, where Windows has black.
    """
    # Contrast with white is 1.05 / (L + .05) and with black (L + .05) / .05.
    return QColor('black') if (_luminance(color) + .05) ** 2 > 1.05 * .05 else QColor('white')


class SurfaceColors:
    """What cards and controls are painted with, derived from a palette so every desktop theme works."""

    def __init__(self, palette: QPalette):
        window = palette.color(QPalette.Active, QPalette.Window)
        text = palette.color(QPalette.Active, QPalette.WindowText)
        self.window, self.text = window, text
        self.dark = dark = window.lightnessF() < text.lightnessF()
        self.card = mix(window, QColor('white'), .06 if dark else .7)
        self.hover = mix(self.card, text, .07 if dark else .04)
        self.selected = mix(window, text, .08)  # The open page, which lies on the window itself.
        self.pressed = mix(self.card, text, .04 if dark else .07)
        # Windows' value. It is see-through, so it is softer on a white card than on the window.
        self.edge = None if dark else QColor(0, 0, 0, 15)
        self.line = mix(window, text, .13)
        self.accent = palette.color(QPalette.Active, QPalette.Highlight)
        self.on_accent = readable_on(self.accent)
        self.secondary = mix(window, text, .65)  # Also the line under a text field, so it stays readable.
        self.disabled = mix(window, text, .4)
        # Buttons and fields lie on the window and on cards, so they contrast with both.
        self.control = mix(self.card, text, .08) if dark else mix(self.card, QColor('white'), .8)
        self.control_hover = mix(self.card, text, .13 if dark else .05)
        self.control_pressed = mix(self.card, text, .05 if dark else .09)
        self.field = mix(window, QColor('black'), .25) if dark else QColor('white')


def surface_colors() -> SurfaceColors:
    """The colours for the application's palette now.

    Never a widget's own palette: Qt puts the application style sheet's fills in there.
    """
    return SurfaceColors(QApplication.palette())


def paint_surface(painter, rect, radius, fill=None, edge=None, width=1):
    """Fill a rounded rectangle inside ``rect``; ``edge`` adds an outline ``width`` pixels wide."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(edge, width) if edge else Qt.NoPen)
    painter.setBrush(fill if fill else Qt.NoBrush)
    inset = width / 2 if edge else 0
    painter.drawRoundedRect(QRectF(rect).adjusted(inset, inset, -inset, -inset), radius, radius)
    painter.restore()


def paint_chevron(painter, center, color, direction='right'):
    """A small arrow that points ``right``, ``up`` or ``down``, the same in every desktop style."""
    points = {'right': ((-2, -4), (2, 0), (-2, 4)),
              'down': ((-4, -2), (0, 2), (4, -2)),
              'up': ((-4, 2), (0, -2), (4, 2))}[direction]
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(color, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawPolyline([QPointF(center.x() + x, center.y() + y) for x, y in points])
    painter.restore()


def paint_action(button, painter, radius, card=False):
    """Paint a clickable row's background: hover and press fills, and an outline for keyboard focus.

    With ``card`` the row is a card of its own, so it also has a fill at rest.
    """
    option = QStyleOptionToolButton()
    button.initStyleOption(option)
    colors = surface_colors()
    fill = colors.card if card else None
    if button.isEnabled() and button.isDown():
        fill = colors.pressed
    elif button.isEnabled() and option.state & QStyle.State_MouseOver:
        fill = colors.hover
    paint_surface(painter, button.rect(), radius, fill, colors.edge if card else None)
    if option.state & QStyle.State_HasFocus and option.state & QStyle.State_KeyboardFocusChange:
        paint_surface(painter, button.rect(), radius, edge=colors.accent, width=2)


class LauncherCard(QFrame):
    """A passive card; its header is content, and it never reacts to the pointer."""

    def paintEvent(self, event):
        colors = surface_colors()
        paint_surface(QPainter(self), self.rect(), CARD_RADIUS, colors.card, colors.edge)


class Divider(QWidget):
    """The hairline between a card's header and its rows."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), surface_colors().line)


class LauncherActionRow(QToolButton):
    """Two-line action with a trailing chevron.

    Plain, it is a row inside a card, with 12/10 padding. With an ``icon``, the name of a symbol, it is
    a card itself: filled, with a 28-pixel picture, like the Windows Home page's navigation cards.
    """
    ICON_SIZE = 28

    def __init__(self, title, subtitle, parent=None, icon=None):
        super().__init__(parent)
        self.title = title
        self.subtitle = subtitle
        self.picture = None
        self.is_card = icon is not None
        self.padding = QSize(12, 10) if icon is None else QSize(16, 14)
        self.setAutoRaise(icon is None)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(title)
        self.setAccessibleName(title)
        self.setAccessibleDescription(subtitle)
        self.setMinimumWidth(80)
        self.setFixedHeight(self.sizeHint().height())
        if icon is not None:
            from .symbols import show_symbol  # It needs this module's colours.
            show_symbol(self, icon)

    def setIcon(self, icon):
        """Keep the picture for paintEvent, which draws everything here."""
        self.picture = icon
        self.update()

    def _font(self, pixels):
        font = QFont(self.font())
        font.setPixelSize(pixels)
        return font

    def sizeHint(self):
        return QSize(200, QFontMetrics(self._font(14)).height() + QFontMetrics(self._font(12)).height() + 2 * self.padding.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_action(self, painter, CARD_RADIUS if self.is_card else ROW_RADIUS, card=self.is_card)
        colors = surface_colors()
        color = QColor(colors.text if self.isEnabled() else colors.disabled)
        left, top = self.padding.width(), self.padding.height()
        if self.picture is not None and not self.picture.isNull():
            area = QRect(left, (self.height() - self.ICON_SIZE) // 2, self.ICON_SIZE, self.ICON_SIZE)
            self.picture.paint(painter, area, Qt.AlignCenter, QIcon.Normal if self.isEnabled() else QIcon.Disabled)
            left += self.ICON_SIZE + 12
        width = max(1, self.width() - left - 36)
        painter.setFont(self._font(14))
        painter.setPen(color)
        height = painter.fontMetrics().height()
        title = painter.fontMetrics().elidedText(self.title, Qt.ElideRight, width)
        painter.drawText(QRect(left, top, width, height), Qt.AlignLeft | Qt.AlignVCenter, title)
        painter.setFont(self._font(12))
        painter.setPen(colors.secondary if self.isEnabled() else colors.disabled)
        subtitle = painter.fontMetrics().elidedText(self.subtitle, Qt.ElideRight, width)
        painter.drawText(QRect(left, top + height, width, painter.fontMetrics().height()),
                         Qt.AlignLeft | Qt.AlignVCenter, subtitle)
        paint_chevron(painter, QPointF(self.width() - 18, self.height() / 2), color)


class DisclosureButton(QToolButton):
    """A checkable chevron that opens what is under it: right when closed, down when open."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(32, 32)

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_action(self, painter, ROW_RADIUS)
        paint_chevron(painter, QRectF(self.rect()).center(), surface_colors().text,
                      'down' if self.isChecked() else 'right')
