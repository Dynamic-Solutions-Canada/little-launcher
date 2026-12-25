"""The About page, in the family's card order: identity, updates, links (UI-5)."""
from html import escape
import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import i18n
from .desktop import ICON, application_version
from .launcher_settings import text_label
from .settings_page import SettingsPage, card, icon_label, strong_label
from .update_page import UpdateControls
from .updates import REPOSITORY

SOURCE_CODE = 'https://github.com/' + REPOSITORY
SUPPORT = SOURCE_CODE + '/issues/new/choose'
LICENSE = SOURCE_CODE + '/blob/main/LICENSE'
PRIVACY_POLICY = 'https://www.dynamic-solutions.ca/privacy/little-launcher'


def bundled_licenses() -> Path | None:
    """The AppImage's folder of licences for the software inside it; None when run from source."""
    directory = Path(os.environ.get('APPDIR', '/nonexistent')) / 'usr/share/licenses'
    return directory if directory.is_dir() else None


def link(text, address: QUrl):
    """A line of text that opens an address, reachable with the keyboard."""
    label = text_label('')
    label.setTextFormat(Qt.RichText)
    label.setText(f'<a href="{escape(address.toString())}">{escape(text)}</a>')
    label.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
    label.setAccessibleName(text)
    label.linkActivated.connect(lambda: QDesktopServices.openUrl(address))
    return label


class AboutPage(SettingsPage):
    """Windows also has a Diagnostics card, for its log folder; the Linux app writes no log."""

    def __init__(self, updates, parent=None):
        super().__init__(i18n.t('kit.nav.about'), parent=parent)
        self.content.addWidget(card(self._identity()))
        self.content.addWidget(card(strong_label(i18n.t('kit.about.updates')), UpdateControls(updates), spacing=8))
        self.content.addWidget(card(*self._links(), spacing=4))

    @staticmethod
    def _identity():
        identity = QWidget()
        row = QHBoxLayout(identity)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        row.addWidget(icon_label(QIcon(str(ICON)), 64), 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(strong_label('Little Launcher', 20))
        text.addWidget(text_label(i18n.t('kit.about.version', version=application_version()), muted=True))
        text.addSpacing(8)
        text.addWidget(text_label(i18n.t('about.trayDescription')))
        row.addLayout(text, 1)
        return identity

    @staticmethod
    def _links():
        yield strong_label(i18n.t('kit.about.links'))
        for key, address in (('kit.about.source-code', SOURCE_CODE), ('kit.about.privacy-policy', PRIVACY_POLICY),
                             ('kit.about.support', SUPPORT), ('kit.about.license', LICENSE)):
            yield link(i18n.t(key), QUrl(address))
        licenses = bundled_licenses()
        if licenses:
            yield link(i18n.t('kit.about.third-party-notices'), QUrl.fromLocalFile(str(licenses)))
