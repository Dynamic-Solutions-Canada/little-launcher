"""Native Cloud Sync page following the Windows provider/card/section layout."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget)
from . import i18n
from .launcher_card import DisclosureButton, LauncherCard
from .symbols import show_symbol
from .toggle_switch import ToggleSwitch
from .item_toolbar import ActionFlowLayout
from .launcher_settings import text_label
from .settings_page import CARD_MARGINS, SettingsPage


class Destination(LauncherCard):
    def __init__(self, title, status, icon, supported=True, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*CARD_MARGINS)
        layout.setSpacing(8)
        header = QHBoxLayout()
        header.setSpacing(12)
        image = QLabel()
        image.setFixedSize(20, 20)
        show_symbol(image, icon)
        header.addWidget(image)
        labels = QWidget()
        labels.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text = QVBoxLayout(labels)
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(0)
        text.addWidget(text_label(title))
        self.status = text_label(status, 12, True)
        text.addWidget(self.status)
        header.addWidget(labels, 1)
        self.enabled = ToggleSwitch()
        self.enabled.setAccessibleName(i18n.t('sync.destination.enableNamed', destination=title))
        self.enabled.setEnabled(supported)
        header.addWidget(self.enabled)
        self.expand = DisclosureButton()
        self.expand.setAccessibleName(i18n.t('sync.destination.expandNamed', destination=title))
        header.addWidget(self.expand)
        layout.addLayout(header)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(0, 4, 0, 0)
        self.content.setSpacing(8)
        layout.addWidget(self.body)
        self.body.setVisible(False)
        self.expand.toggled.connect(self._expanded)

    def _expanded(self, expanded):
        self.body.setVisible(expanded)


class CloudSyncPage(SettingsPage):
    """Destinations, automatic sync and manual actions, in the Windows page's order."""

    def __init__(self, sync, download, upload, parent=None):
        super().__init__(i18n.t('sync.title'), i18n.t('sync.description'), parent)
        self.sync = sync
        layout = self.content
        self.add_section(i18n.t('sync.destinations.title'), first=True)
        layout.addWidget(text_label(i18n.t('sync.destinations.linuxDescription'), 12, True))
        self.onedrive = Destination('OneDrive', '', 'cloud')
        self.onedrive.enabled.setChecked(sync.state.get('Enabled', True))
        self.onedrive.enabled.toggled.connect(sync.set_enabled)
        self.hint = text_label('', 12, True)
        self.onedrive.content.addWidget(self.hint)
        accounts = QHBoxLayout()
        accounts.setSpacing(8)
        self.sign_in = QPushButton(i18n.t('sync.signInButton'))
        self.sign_in.clicked.connect(sync.sign_in)
        self.sign_out = QPushButton(i18n.t('common.signOut'))
        self.sign_out.clicked.connect(sync.sign_out)
        self.cancel = QPushButton(i18n.t('sync.cancelSignIn'))
        self.cancel.clicked.connect(sync.cancel)
        accounts.addWidget(self.sign_in)
        accounts.addWidget(self.sign_out)
        accounts.addWidget(self.cancel)
        accounts.addStretch()
        self.onedrive.content.addLayout(accounts)
        layout.addWidget(self.onedrive)
        for name, icon in (('Google Drive', 'cloud'),
                            (i18n.t('sync.webDav.title'), 'globe'),
                            (i18n.t('sync.folder.title'), 'folder'),
                            (i18n.t('sync.sftp.title'), 'server')):
            destination = Destination(name, i18n.t('sync.status.notAvailableOnLinux'), icon, supported=False)
            destination.content.addWidget(text_label(i18n.t('sync.destinations.notImplemented'), 12, True))
            layout.addWidget(destination)
        self.add_section(i18n.t('sync.auto.section'))
        self.automatic = ToggleSwitch()
        self.automatic.setChecked(sync.state.get('Automatic', False))
        self.automatic.toggled.connect(self._automatic)
        self.automatic_row = self.add_row(
            i18n.t('sync.auto.title'), i18n.t('sync.auto.description'), self.automatic,
            icon='sync')
        self.interval = QSpinBox()
        self.interval.setRange(1, 1440)
        self.interval.setFixedWidth(140)
        self.interval.setValue(sync.state.get('IntervalMinutes', 5))
        self.interval.valueChanged.connect(sync.set_interval)
        self.add_row(i18n.t('sync.auto.interval'), i18n.t('sync.auto.intervalDescription'), self.interval,
                     icon='clock')
        self.add_section(i18n.t('sync.actions.title'))
        action_body = QWidget()
        actions = ActionFlowLayout(action_body)
        self.test = QPushButton(i18n.t('sync.actions.testAll'))
        self.test.clicked.connect(sync.test_connection)
        self.upload = QPushButton(i18n.t('sync.actions.upload'))
        self.upload.clicked.connect(upload)
        self.download = QPushButton(i18n.t('sync.actions.download'))
        self.download.clicked.connect(download)
        for button in (self.test, self.upload, self.download): actions.addWidget(button)
        layout.addWidget(action_body)
        self.notice = text_label('', 12)
        self.notice.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.notice)
        sync.account_changed.connect(lambda *_: self.update_state())
        sync.state_changed.connect(self.update_state)
        sync.busy_changed.connect(lambda *_: self.update_state())
        sync.status.connect(self.notice.setText)
        self.update_state()

    def _automatic(self, enabled):
        if not self.sync.set_automatic(enabled):
            self.automatic.blockSignals(True)
            self.automatic.setChecked(self.sync.state.get('Automatic', False))
            self.automatic.blockSignals(False)

    def update_state(self):
        busy = self.sync.job is not None
        signed_in = self.sync.signed_in
        self.onedrive.status.setText(self.sync.account_name or i18n.t('sync.status.connected' if signed_in else 'sync.status.notSignedIn'))
        self.hint.setText(i18n.t('sync.oneDrive.signedInHint' if signed_in else 'sync.oneDrive.linuxSignInHint'))
        self.sign_in.setVisible(not signed_in)
        self.sign_out.setVisible(signed_in)
        self.sign_in.setEnabled(not busy)
        self.sign_out.setEnabled(not busy)
        self.cancel.setVisible(busy and self.sync.cancellable)
        self.onedrive.enabled.setEnabled(not busy)
        self.onedrive.enabled.blockSignals(True)
        self.onedrive.enabled.setChecked(self.sync.state.get('Enabled', True))
        self.onedrive.enabled.blockSignals(False)
        for button in (self.test, self.upload, self.download):
            button.setEnabled(not busy and signed_in and self.sync.state.get('Enabled', True))
        reason = self.sync.automatic_unavailable_reason()
        self.automatic.setEnabled(not busy and (not reason or self.sync.state.get('Automatic', False)))
        self.automatic.setToolTip(reason or i18n.t('sync.auto.tooltip'))
        self.automatic_row.subtitle.setText(reason or i18n.t('sync.auto.description'))
        self.upload.setEnabled(not busy and not reason)
        self.upload.setToolTip(reason or i18n.t('sync.actions.uploadTooltip'))
        self.interval.setEnabled(not busy)
        self.automatic.blockSignals(True)
        self.automatic.setChecked(self.sync.state.get('Automatic', False))
        self.automatic.blockSignals(False)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.sync.check_account)
