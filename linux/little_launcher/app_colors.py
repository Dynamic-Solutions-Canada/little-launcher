"""Light and dark colours that match the chosen or reported theme, on desktops where Qt falls short.

Qt alone is not enough in two cases. On GNOME it starts from an older setting that says light, hears only
of later changes, and then recolours the title bar but not the windows. On KDE, the desktop's own Qt support ignores an
app that asks for a theme other than the desktop's.
"""
import os

from PySide6.QtCore import QObject, Qt, SLOT, Slot
from PySide6.QtDBus import QDBus, QDBusConnection, QDBusMessage, QDBusVariant
from PySide6.QtGui import QColor, QPalette

# What Qt's own KDE support paints windows with when the desktop has no colours written down, as on a new
# Plasma account. It is KDE 3's beige, which no current desktop uses.
_NO_KDE_COLORS = QColor('#d6d2d0')
_BREEZE_ACCENT = QColor('#3daee9')

# The values of the saved AppTheme preference, in order.
_SCHEMES = (Qt.ColorScheme.Unknown, Qt.ColorScheme.Light, Qt.ColorScheme.Dark)


def is_dark(palette: QPalette) -> bool:
    return palette.color(QPalette.Window).lightnessF() < palette.color(QPalette.WindowText).lightnessF()


def neutral_palette(dark: bool, accent: QColor) -> QPalette:
    """Plain light or dark colours that keep the desktop's accent."""
    palette = QPalette(QColor('#2d2d30' if dark else '#efefef'), QColor('#202124' if dark else '#f3f3f3'))
    if dark:
        palette.setColor(QPalette.Base, QColor('#18191b'))  # Qt would make lists and fields pure black.
    for group in (QPalette.Active, QPalette.Inactive):
        palette.setColor(group, QPalette.Highlight, accent)
        palette.setColor(group, QPalette.HighlightedText, QColor('white' if accent.lightnessF() < .6 else 'black'))
    palette.setColor(QPalette.Link, QColor('#6cb8f6' if dark else '#0a64ad'))
    return palette


# The desktop's settings service: name, path and interface.
_PORTAL = ('org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop', 'org.freedesktop.portal.Settings')


def desktop_scheme():
    """Whether the desktop prefers dark or light, asked from the desktop itself, or None without an answer.

    Waits at most half a second. Every desktop with a settings portal answers, GNOME and KDE included.
    """
    request = QDBusMessage.createMethodCall(*_PORTAL, 'Read')
    request.setArguments(['org.freedesktop.appearance', 'color-scheme'])
    reply = QDBusConnection.sessionBus().call(request, QDBus.CallMode.Block, 500)
    if reply.type() != QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
        return None
    value = reply.arguments()[0]
    while isinstance(value, QDBusVariant):  # This older call wraps its answer twice.
        value = value.variant()
    return {0: Qt.ColorScheme.Light, 1: Qt.ColorScheme.Dark, 2: Qt.ColorScheme.Light}.get(value)


class AppColors(QObject):
    """Keeps the app's palette in step with the theme picker and the desktop."""

    def __init__(self, application, parent=None):
        super().__init__(parent)
        self.application = application
        self.wanted = Qt.ColorScheme.Unknown
        application.styleHints().colorSchemeChanged.connect(self.apply)
        # Qt stays silent about a change to what it wrongly believed already.
        QDBusConnection.sessionBus().connect(*_PORTAL, 'SettingChanged', self, SLOT('desktop_changed(QDBusMessage)'))

    def set_theme(self, value: int) -> None:
        """Use the saved choice: 0 follows the desktop, 1 is light and 2 is dark."""
        self.wanted = _SCHEMES[value]
        self.application.styleHints().setColorScheme(self.wanted)
        self.apply()

    @Slot(QDBusMessage)
    def desktop_changed(self, message):
        """A desktop setting changed; only the light or dark preference matters here."""
        if message.arguments()[:2] == ['org.freedesktop.appearance', 'color-scheme']:
            self.apply()

    def apply(self, *_):
        """Take the desktop's colours, and replace them only when they contradict the theme."""
        self.application.setPalette(QPalette())
        palette = self.application.palette()
        if palette.color(QPalette.Window) == _NO_KDE_COLORS:
            wants_dark = self.application.styleHints().colorScheme() == Qt.ColorScheme.Dark
            palette = neutral_palette(wants_dark, _BREEZE_ACCENT)
            self.application.setPalette(palette)
        follows = self.wanted == Qt.ColorScheme.Unknown
        # KDE's own colour scheme is always right when the app follows it, whatever Qt calls it.
        if follows and 'KDE' in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':'):
            return
        scheme = desktop_scheme() or self.application.styleHints().colorScheme() if follows else self.wanted
        if scheme == Qt.ColorScheme.Unknown:
            return
        dark = scheme == Qt.ColorScheme.Dark
        if is_dark(palette) != dark:
            self.application.setPalette(neutral_palette(dark, palette.color(QPalette.Highlight)))
