"""The "Our other apps" page (PROMO-4): one card per app, opened in the user's browser."""
from PySide6.QtCore import QSize, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QPushButton, QSizePolicy, QVBoxLayout, QWidget

from . import i18n
from .launcher_settings import text_label
from .promo_feed import PromotedAppsFeed
from .settings_page import CARD_GAP, SettingsPage, card, icon_label

ICON_SIZE = 40
SPACING = 16

# Below this width for the text, the button moves under it (the Windows page's MinContentWidth).
MINIMUM_TEXT_WIDTH = 240


class TrailingActionRow(QWidget):
    """An icon, text and a button in a row; the button drops under the text when space is short.

    The parts are placed by hand because the arrangement, and so the height, depends on the width,
    which a Qt layout cannot express.
    """

    def __init__(self, icon, text, action, parent=None):
        super().__init__(parent)
        self.icon, self.text, self.action = icon, text, action
        for part in (icon, text, action):
            part.setParent(self)
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _measure(self, width):
        """Return (stacked, text width, text height, total height) for a row this wide."""
        action = self.action.sizeHint()
        beside = width - ICON_SIZE - action.width() - 2 * SPACING
        stacked = beside < MINIMUM_TEXT_WIDTH
        text_width = max(1, width - ICON_SIZE - SPACING if stacked else beside)
        text_height = self.text.heightForWidth(text_width)
        if stacked:
            return True, text_width, text_height, max(ICON_SIZE, text_height + CARD_GAP + action.height())
        return False, text_width, text_height, max(ICON_SIZE, text_height, action.height())

    def heightForWidth(self, width):
        return self._measure(width)[3]

    def sizeHint(self):
        width = ICON_SIZE + MINIMUM_TEXT_WIDTH + self.action.sizeHint().width() + 2 * SPACING
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self):
        """The narrow arrangement's width: the wide one must not stop the window from shrinking."""
        return QSize(ICON_SIZE + SPACING + self.action.sizeHint().width(), ICON_SIZE)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        stacked, text_width, text_height, total = self._measure(self.width())
        action = self.action.sizeHint()
        left = ICON_SIZE + SPACING
        top = 0 if stacked else (total - text_height) // 2
        self.icon.move(0, (total - ICON_SIZE) // 2)
        self.text.setGeometry(left, top, text_width, text_height)
        if stacked:
            self.action.setGeometry(left, text_height + CARD_GAP, action.width(), action.height())
        else:
            self.action.setGeometry(self.width() - action.width(), (total - action.height()) // 2, action.width(), action.height())


class OtherAppsPage(SettingsPage):
    """Lists the publisher's other apps; looks for a newer list each time it is opened."""

    def __init__(self, directory, parent=None, feed=None):
        """``directory`` keeps the last downloaded list. ``feed`` replaces the real one in tests."""
        super().__init__(i18n.t('kit.nav.other-apps'), i18n.t('linuxOtherApps.subtitle'), parent)
        self.cards = QVBoxLayout()
        self.cards.setContentsMargins(0, CARD_GAP, 0, 0)
        self.cards.setSpacing(CARD_GAP)
        self.content.addLayout(self.cards)
        self.feed = feed or PromotedAppsFeed(directory, self)
        self.feed.changed.connect(self._show)

    def showEvent(self, event):
        super().showEvent(event)
        # A spontaneous event is the desktop restoring the window, not the user opening the page.
        if not event.spontaneous():
            self.feed.open()

    def _show(self, apps, copy):
        """Replace the cards with this list, reading icons from the copy it came with."""
        while self.cards.count():
            self.cards.takeAt(0).widget().deleteLater()
        for app in apps:
            self.cards.addWidget(self._card(app, copy.icon(app.icon)))

    @staticmethod
    def _card(app, icon_path):
        text = QWidget()
        lines = QVBoxLayout(text)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(2)
        lines.addWidget(text_label(app.name))
        lines.addWidget(text_label(app.description(), 12, muted=True))

        button = QPushButton(app.button_text())
        # Every button says the same words, so a screen reader needs the app's name with them.
        button.setAccessibleName(app.button_text() + ': ' + app.name)
        button.setToolTip(app.url)
        button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(app.url)))
        frame = card(TrailingActionRow(icon_label(QIcon(str(icon_path)), ICON_SIZE), text, button))
        frame.setObjectName('other-app-' + app.app_id)
        return frame
