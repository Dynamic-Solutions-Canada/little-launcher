"""Desktop-native Settings navigation with familiar cross-platform section order."""
from copy import deepcopy
import json
import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from . import i18n
from .about_page import AboutPage
from .desktop import set_autostart
from .document import validate_document, DocumentError, launcher_hidden, launcher_supported, new_launcher, sync_envelope, web_address
from .editor import ItemsEditor
from .forms import BookmarkDialog, LauncherDialog
from .storage import atomic_write
from .portable_icons import pack_icons
from .bookmarks import BookmarkActions
from .icons import LauncherIcons
from .item_toolbar import ActionFlowLayout
from .app_colors import AppColors
from .elided_combo import ElidedComboBox
from .symbols import show_symbol
from .toggle_switch import ToggleSwitch
from .launcher_card import Divider, LauncherActionRow, LauncherCard
from .launcher_settings import SettingsRow, text_label
from .other_apps_page import OtherAppsPage
from .sandbox_prompt import SandboxPrompt
from .settings_navigation import SettingsNavigation
from .settings_page import CARD_MARGINS, SettingsPage, card
from .update_controller import UpdateController
from .web_presets import WEB_PRESETS


class SettingsWindow(QMainWindow):
    extensions_requested = Signal(str)
    open_requested = Signal(str)
    items_editor_opened = Signal(str)
    profile_action_requested = Signal(str, str, object)

    def __init__(self, controller, integration):
        super().__init__()
        self.controller = controller
        self.integration = integration
        self.sandbox = SandboxPrompt(self)
        self.sandbox.changed.connect(self._show_sandbox)
        self.page_icon_for = lambda identifier: None
        self.bookmark_actions = BookmarkActions(controller, self)
        self.updates=UpdateController(controller,self)
        self.setWindowTitle(i18n.t('settings.windowTitle'))
        self.resize(900, 700)
        self.navigation = SettingsNavigation()
        self.pages = QStackedWidget()
        self.page_widgets = {}
        self._build_pages()
        body = QWidget()
        self.setCentralWidget(body)
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.navigation)
        layout.addWidget(self.pages, 1)
        self.navigation.page_selected.connect(self._show_page)
        self.go_to('home')
        self.controller.changed.connect(self.refresh)
        self.controller.local_changed.connect(self.refresh)
        self.controller.hidden_notice.connect(self.hidden_notice)
        self.controller.failed.connect(lambda text: QMessageBox.warning(self, i18n.t('settings.changesNotSaved'), text))
        self.editors = {}
        self.refresh()

    def _build_pages(self):
        """Create the pages in the family's order: this app's own, then the footer (UI-2)."""
        def add(key, text, page, symbol):
            self.navigation.add_page(key, i18n.t(text), symbol)
            self.page_widgets[key] = page
            self.pages.addWidget(page)
        add('home', 'home.title', self._home(), 'home')
        add('launchers', 'launchers.title', self._launchers(), 'launchers')
        add('sync', 'sync.title', self._sync(), 'sync')
        self.navigation.add_gap()
        add('other-apps', 'kit.nav.other-apps', OtherAppsPage(self.controller.directory / 'promoted-apps'), 'puzzle')
        add('about', 'kit.nav.about', AboutPage(self.updates), 'info')
        add('settings', 'kit.settings.title', self._system(), 'settings')

    def _show_page(self, key):
        self.pages.setCurrentWidget(self.page_widgets[key])

    def go_to(self, key):
        """Open a page by its stable key: home, launchers, sync, other-apps, about or settings."""
        self.navigation.go_to(key)

    @staticmethod
    def _text(layout, text):
        label = text_label(text, muted=True)
        layout.addWidget(label)
        return label

    def hidden_notice(self, text):
        from PySide6.QtCore import Qt
        box = QMessageBox(QMessageBox.Information, i18n.t('launchers.hiddenNotice.title'), text, QMessageBox.Ok, self)
        box.setTextFormat(Qt.PlainText)
        box.exec()

    def _home(self):
        page = SettingsPage('Little Launcher', i18n.t('about.trayDescription'))
        page.add_section(i18n.t('home.title'))
        for key, title, description, symbol in (
                ('launchers', 'launchers.title', 'home.launchersCard.description', 'launchers'),
                ('sync', 'sync.title', 'home.syncCard.linuxDescription', 'sync')):
            row = LauncherActionRow(i18n.t(title), i18n.t(description), icon=symbol)
            row.clicked.connect(lambda _=False, key=key: self.go_to(key))
            page.content.addWidget(row)
        self.summary = self._text(page.content, '')
        return page

    def _launchers(self):
        page = SettingsPage(i18n.t('launchers.title'), i18n.t('launchers.description'))
        add = QPushButton(i18n.t('launchers.addButton'))
        add.setObjectName('add-launcher')
        show_symbol(add, 'add')
        menu = QMenu(add)
        show_symbol(menu.addAction(i18n.t('launchers.addMenu.shortcuts'), lambda: self.add(False)), 'list')
        show_symbol(menu.addAction(i18n.t('launchers.addMenu.webPage'), lambda: self.add(True)), 'globe')
        menu.addSeparator()
        menu.setToolTipsVisible(True)
        for preset in WEB_PRESETS:
            action = menu.addAction(preset.name, lambda preset=preset: self.add_preset(preset))
            action.setToolTip(i18n.t('launchers.addMenu.messagingPresetHint'))
            show_symbol(action, preset.symbol)
        add.setMenu(menu)
        add.setProperty('opensMenu', True)  # Room for the chevron; see app_style.py.
        page.content.addSpacing(8)
        page.content.addWidget(add, 0, Qt.AlignLeft)
        page.content.addSpacing(8)
        self.launcher_cards = QVBoxLayout()
        self.launcher_cards.setContentsMargins(0, 0, 0, 0)
        self.launcher_cards.setSpacing(8)
        page.content.addLayout(self.launcher_cards)
        return page

    @staticmethod
    def _item_count(items):
        return sum(SettingsWindow._item_count(item.get('Children', [])) if item.get('IsGroup') else 1
                   for item in items if not item.get('IsColumnBreak'))

    def _launcher_card(self, launcher):
        """Match LaunchersPage's icon header, Settings then Items, and sibling bulk action."""
        identifier = launcher['Id']
        card = LauncherCard()
        card.setObjectName('launcher-card-' + identifier)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*CARD_MARGINS)
        layout.setSpacing(8)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(LauncherIcons.resolve(launcher).pixmap(16, 16))
        icon.setFixedSize(16, 16)
        header.addWidget(icon)
        title = QLabel(launcher.get('Name', 'Launcher'))
        title.setTextFormat(Qt.PlainText)
        enabled_here = self.controller.enabled(identifier)
        # A launcher disabled on this device is dimmed but its switch stays live.
        title.setEnabled(enabled_here)
        title.setToolTip(title.text())
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        font = QFont(title.font())
        font.setPixelSize(14)
        font.setWeight(QFont.DemiBold)
        title.setFont(font)
        header.addWidget(title, 1)
        controls = QHBoxLayout()
        controls.setSpacing(4)
        controls.setContentsMargins(0, 0, 0, 0)
        position = next(index for index, row in enumerate(self.controller.launchers) if row['Id'] == identifier)
        def action(name, tooltip, accessible, symbol, callback, enabled=True):
            button = QToolButton()
            button.setObjectName(name + '-' + identifier)
            button.setAutoRaise(True)
            show_symbol(button, symbol)
            button.setIconSize(QSize(12, 12))
            button.setFixedSize(24, 24)
            button.setToolTip(i18n.t(tooltip))
            button.setAccessibleName(i18n.t(accessible, launcher=launcher.get('Name', 'Launcher')))
            button.setEnabled(enabled)
            button.clicked.connect(callback)
            controls.addWidget(button)
        action('move-up', 'common.moveUp', 'launchers.card.moveUpNamed', 'move-up', lambda: self.move_launcher(identifier, -1), position > 0)
        action('move-down', 'common.moveDown', 'launchers.card.moveDownNamed', 'move-down', lambda: self.move_launcher(identifier, 1), position < len(self.controller.launchers) - 1)
        action('delete-launcher', 'common.delete', 'launchers.card.deleteNamed', 'delete', lambda: self.remove_launcher(identifier))
        header.addWidget(self._enabled_switch(launcher))
        header.addLayout(controls)
        layout.addLayout(header)
        layout.addWidget(Divider())
        # Visual-only dimming (matches Windows' 50% opacity) so a launcher disabled on this
        # device can still be edited; unsupported launchers keep their existing disabled look.
        def dim(widget):
            if launcher_supported(launcher) and not enabled_here:
                effect = QGraphicsOpacityEffect(widget)
                effect.setOpacity(0.5)
                widget.setGraphicsEffect(effect)
        address = web_address(launcher)
        subtitle = (address or i18n.t('launchers.card.noWebAddress')) if launcher.get('Kind') == 1 else i18n.t('launchers.card.settingsSubtitle')
        if not self.controller.enabled(identifier):
            subtitle = (i18n.t('launchers.card.hiddenOnLinux', platform=launcher.get('Platform','windows').capitalize()) if launcher_hidden(launcher)
                        else i18n.t('launchers.card.disabledOnDevice', subtitle=subtitle))
        settings = LauncherActionRow(i18n.t('common.settings'), subtitle)
        settings.setObjectName('launcher-settings-' + identifier)
        settings.setEnabled(not launcher_hidden(launcher))
        dim(settings)
        settings.clicked.connect(lambda: self.configure(identifier))
        layout.addWidget(settings)
        if launcher.get('Kind', 0) != 1:
            count = self._item_count(launcher.get('Items', []))
            subtitle = i18n.plural('launchers.card.itemCountHiddenOnLinux' if launcher_hidden(launcher) else 'launchers.itemCount', count)
            items = LauncherActionRow(i18n.t('launchers.card.items'), subtitle)
            items.setObjectName('launcher-items-' + identifier)
            read_only = launcher.get('IsShared') and not launcher.get('IsSharedOwner') and not launcher.get('SharedTwoWay')
            items.setEnabled(not read_only and not launcher_hidden(launcher))
            dim(items)
            items.setAccessibleName(i18n.t('launchers.card.editItems', launcher=launcher.get('Name', 'Launcher')))
            items.clicked.connect(lambda: self.edit_items(identifier))
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            row.addWidget(items, 1)
            more = QToolButton()
            more.setObjectName('launcher-bulk-' + identifier)
            more.setEnabled(not launcher_hidden(launcher))
            dim(more)
            more.setAutoRaise(True)
            more.setText('…')
            more.setFixedSize(40, items.height())
            bulk_name = i18n.t('launchers.card.bulkActions', launcher=launcher.get('Name', 'Launcher'))
            more.setToolTip(bulk_name)
            more.setAccessibleName(bulk_name)
            # A popup callback keeps the ellipsis free of the extra split-menu arrow.
            def bulk_menu():
                menu = QMenu(more)
                export = menu.addAction(i18n.t('launchers.bulk.exportItems'), lambda: self.export_items(identifier))
                export.setEnabled(bool(launcher.get('Items')))
                imported = menu.addAction(i18n.t('launchers.bulk.importItems'), lambda: self.import_items(identifier))
                imported.setEnabled(not read_only)
                bookmarks=menu.addAction(i18n.t('launchers.bulk.importBookmarks'),lambda:self.import_browser_bookmarks(identifier))
                bookmarks.setEnabled(not read_only)
                menu.exec(more.mapToGlobal(more.rect().bottomLeft()))
            more.clicked.connect(bulk_menu)
            row.addWidget(more)
            layout.addLayout(row)
        return card

    def _enabled_switch(self, launcher):
        """Header switch for "Enabled on this device"; greyed out and off when unsupported here."""
        identifier = launcher['Id']
        name = i18n.t('launchers.card.enabledOnDevice', launcher=launcher.get('Name', 'Launcher'))
        box = ToggleSwitch()
        box.setObjectName('launcher-enabled-' + identifier)
        box.setToolTip(name)
        box.setAccessibleName(name)
        box.setChecked(self.controller.enabled(identifier))
        box.setEnabled(launcher_supported(launcher))
        box.toggled.connect(lambda enabled: self.set_launcher_enabled(identifier, enabled, box))
        return box

    def set_launcher_enabled(self, identifier, enabled, box=None):
        """Apply a device-only enablement change, confirming before anything is closed.

        Cancelling restores the checkbox without touching the controller. The list rebuilds
        itself from the controller's local_changed signal after a successful change.
        """
        def restore():
            if box is not None:
                with QSignalBlocker(box):
                    box.setChecked(self.controller.enabled(identifier))
        if not enabled and QMessageBox.question(self, i18n.t('launchers.disable.title'), i18n.t('launchers.disable.message'),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            restore()
            return
        if not self.controller.set_enabled(identifier, enabled):
            restore()

    def move_launcher(self, identifier, delta):
        def move(document):
            launchers = document['Launchers']
            index = next((i for i, row in enumerate(launchers) if row['Id'] == identifier), -1)
            if index >= 0 and 0 <= index + delta < len(launchers):
                launchers.insert(index + delta, launchers.pop(index))
        self.controller.edit(move)

    def export_items(self, identifier):
        launcher = self.controller.launcher(identifier)
        if not launcher or launcher.get('Kind', 0) == 1:
            return
        path, _ = QFileDialog.getSaveFileName(self, i18n.t('launchers.bulk.exportItemsTitle'), 'launcher-items.json', i18n.t('launchers.bulk.jsonFiles') + ' (*.json)')
        if path:
            try:
                atomic_write(Path(path), (json.dumps(launcher.get('Items', []), indent=2) + '\n').encode())
            except OSError as error:
                QMessageBox.warning(self, i18n.t('launchers.bulk.exportFailed'), str(error))

    def import_browser_bookmarks(self, identifier):
        from .bookmark_picker import BookmarkPicker
        from .shortcut_import import append_browser_bookmarks
        launcher=self.controller.launcher(identifier)
        if not launcher or launcher.get('Kind',0)!=0:return
        expected=deepcopy(launcher)
        if expected.get('IsShared') and not expected.get('IsSharedOwner') and not expected.get('SharedTwoWay'):return
        dialog=BookmarkPicker(self,multiple=True)
        if dialog.exec()==QDialog.Accepted:
            try:append_browser_bookmarks(self.controller,expected,dialog.value())
            except DocumentError as error:QMessageBox.warning(self,i18n.t('launchers.bulk.importFailed'),str(error))

    def import_items(self, identifier):
        launcher = self.controller.launcher(identifier)
        if not launcher or launcher.get('Kind', 0) == 1:
            return
        expected = deepcopy(launcher)
        path, _ = QFileDialog.getOpenFileName(self, i18n.t('launchers.bulk.importItemsTitle'), '', i18n.t('launchers.bulk.jsonFiles') + ' (*.json)')
        if not path:
            return
        try:
            imported = json.loads(Path(path).read_text())
            candidate = deepcopy(expected)
            candidate['Items'] = imported
            validate_document({'Launchers': [candidate]})
            if not imported:
                return
            choice = QMessageBox(self)
            choice.setWindowTitle(i18n.t('launchers.bulk.importItemsTitle'))
            choice.setText(i18n.plural('launchers.bulk.foundItems', self._item_count(imported)))
            replace = choice.addButton(i18n.t('launchers.bulk.replace'), QMessageBox.AcceptRole)
            append = choice.addButton(i18n.t('common.add'), QMessageBox.ActionRole)
            choice.setDefaultButton(choice.addButton(QMessageBox.Cancel))  # Replace discards the current items.
            choice.exec()
            if choice.clickedButton() is append:
                candidate['Items'] = deepcopy(expected.get('Items', [])) + imported
            elif choice.clickedButton() is not replace:
                return
            self.controller.replace_launcher(candidate, expected)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, i18n.t('launchers.bulk.importFailed'), str(error))

    def _sync(self):
        from .sync import LauncherSync
        from .sync_page import CloudSyncPage
        self.sync = LauncherSync(self.controller)
        page = CloudSyncPage(self.sync, self.download_cloud, self.upload_cloud)
        self.sync_status = page.notice
        self.auto_sync = page.automatic
        self.sync.upload_review_ready.connect(self._review_upload)
        self.sync.manual_failed.connect(lambda message:QMessageBox.warning(self,i18n.t('sync.review.failedTitle'),message))
        return page

    def download_cloud(self):
        if QMessageBox.question(self, i18n.t('sync.actions.download'), i18n.t('sync.review.downloadConfirm'),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.sync.download()

    def upload_cloud(self):
        self.sync.prepare_upload()

    def _review_upload(self,review):
        dialog=QMessageBox(self);dialog.setWindowTitle(i18n.t('sync.review.conflictTitle' if review['conflict'] else 'sync.review.title'));dialog.setTextFormat(Qt.PlainText)
        download_only=review['action']=='download'
        dialog.setText(i18n.t('sync.review.downloadQuestion') if download_only else
                       i18n.t('sync.review.conflictQuestion') if review['conflict'] else
                       i18n.t('sync.review.uploadQuestion'))
        details=i18n.t('sync.review.changes',added=review['added'],removed=review['removed'],changed=review['changed'])
        if review['iconChanges']:
            details+='\n'+i18n.plural('sync.review.iconChanges',review['iconChanges'],names=', '.join(review['iconNames']))
        details+='\n\n'+i18n.t('sync.review.backupNote')
        dialog.setInformativeText(details)
        upload=None if download_only else dialog.addButton(i18n.t('sync.review.keepDevice'),QMessageBox.AcceptRole)
        download=dialog.addButton(i18n.t('sync.review.keepCloud'),QMessageBox.ActionRole)if download_only or review['conflict']else None
        cancel=dialog.addButton(QMessageBox.Cancel);dialog.setDefaultButton(cancel);dialog.setEscapeButton(cancel)
        dialog.exec()
        if upload is not None and dialog.clickedButton()is upload:self.sync.confirm_upload(review['token'])
        elif download is not None and dialog.clickedButton()is download:self.sync.confirm_upload(review['token'],use_cloud=True)
        else:self.sync.cancel_upload_review(review['token'])

    def _language_row(self):
        """The interface language picker: Match device first, then each language in its own name.

        The choice is device-local (linux.json), never synced. Windows already open keep their
        text, so choosing shows ``language_note``; new dialogs use the language straight away.
        """
        combo = ElidedComboBox()
        combo.setMinimumWidth(200)
        combo.addItem(i18n.t('system.language.matchDevice', language=i18n.NATIVE_NAMES[i18n.device_locale()]), '')
        for identity in i18n.ORDERED:
            combo.addItem(i18n.NATIVE_NAMES[identity], identity)
        saved = i18n.normalize_override(self.controller.preferences.data.get('Language')) or ''
        combo.setCurrentIndex(max(0, combo.findData(saved)))
        self.language_note = text_label(i18n.t('system.language.restartNote'))
        self.language_note.setVisible(False)

        def choose(index):
            value = combo.itemData(index)
            if value == (i18n.normalize_override(self.controller.preferences.data.get('Language')) or ''):
                return
            try:
                self.controller.preferences.set('Language', value)
            except OSError as error:
                QMessageBox.warning(self, i18n.t('system.language.saveFailed'), str(error))
                return
            self.language_note.setVisible(True)

        combo.currentIndexChanged.connect(choose)
        return SettingsRow(i18n.t('kit.settings.language'), i18n.t('system.language.description'), combo)

    def _theme_row(self):
        """The app theme picker, which also applies the saved choice at startup."""
        theme = ElidedComboBox()
        theme.addItems([i18n.t(key) for key in ('kit.settings.use-system-setting', 'kit.settings.light', 'kit.settings.dark')])
        theme.setMinimumWidth(200)
        current = self.controller.preferences.data.get('AppTheme', 0)
        theme.setCurrentIndex(current if current in (0, 1, 2) else 0)

        self.colors = AppColors(QApplication.instance(), self)

        def apply_theme(value, persist=True):
            self.colors.set_theme(value)
            if persist:
                self.controller.preferences.set('AppTheme', value)

        apply_theme(theme.currentIndex(), False)
        theme.currentIndexChanged.connect(apply_theme)
        return SettingsRow(i18n.t('kit.settings.app-theme'), i18n.t('system.theme.description'), theme)

    def _placement_row(self):
        """KDE's tray positioning: a switch, with ``integration_status`` under the card saying what its state means."""
        self.placement_control = ToggleSwitch()
        self.placement_control.toggled.connect(self.set_placement)
        self.integration_status = text_label('', 12, muted=True)
        return SettingsRow(i18n.t('linuxDesktop.placement.title'), i18n.t('linuxDesktop.placement.description'),
                           self.placement_control)

    def _sandbox_row(self):
        """Ubuntu only: the rule that lets web launchers run, to add or remove."""
        self.sandbox_button = QPushButton()
        self.sandbox_button.clicked.connect(self.sandbox.toggle)
        self._show_sandbox()
        return SettingsRow(i18n.t('linuxSandbox.title'), i18n.t('linuxSandbox.description'), self.sandbox_button)

    def _show_sandbox(self):
        if self.sandbox.permission.restricted():
            self.sandbox_button.setText(i18n.t('common.remove' if self.sandbox.can_remove() else 'webPermissions.allow'))

    def _system(self):
        """The Settings page (UI-4), in the Windows order, plus what only Linux needs."""
        page = SettingsPage(i18n.t('kit.settings.title'))
        page.add_section(i18n.t('system.appearance'), first=True)
        start = self.startup_control = ToggleSwitch()
        start.setChecked(self.controller.preferences.data.get('StartAtLogin', True))
        start.toggled.connect(self.autostart)
        page.content.addWidget(card(
            SettingsRow(i18n.t('system.startup.title'), i18n.t('system.startup.description'), start),
            self._language_row(), self._theme_row()))
        page.content.addWidget(self.language_note)
        page.content.addWidget(text_label(i18n.t('system.trayNote'), 12, muted=True))

        page.add_section(i18n.t('linuxDesktop.title'))
        page.content.addWidget(card(self._placement_row()))
        page.content.addWidget(self.integration_status)
        if self.sandbox.permission.restricted():
            page.content.addWidget(card(self._sandbox_row()))

        page.add_section(i18n.t('system.extensions.section'))
        extensions = QPushButton(i18n.t('webExtensions.manage'))
        extensions.clicked.connect(lambda: self.extensions_requested.emit(''))
        page.add_row(i18n.t('system.extensions.title'), i18n.t('system.extensions.manageDescription'), extensions)

        page.add_section(i18n.t('system.backup.section'))
        backup = QWidget()
        actions = ActionFlowLayout(backup)
        for label, callback in (('system.backup.exportLaunchers', self.export_file), ('system.backup.importLaunchers', self.import_file)):
            button = QPushButton(i18n.t(label))
            button.clicked.connect(callback)
            actions.addWidget(button)
        page.content.addWidget(card(SettingsRow(
            i18n.t('system.backup.launchersTitle'), i18n.t('system.backup.launchersDescription'), backup, stacked=True)))
        return page

    def refresh(self):
        while self.launcher_cards.count():
            entry = self.launcher_cards.takeAt(0)
            if entry.widget():
                entry.widget().deleteLater()
        hidden = 0
        for launcher in self.controller.launchers:
            hidden += int(launcher_hidden(launcher))
            self.launcher_cards.addWidget(self._launcher_card(launcher))
        if not self.controller.launchers:
            self._text(self.launcher_cards, i18n.t('launchers.empty'))
        self.summary.setText(i18n.plural('home.summary.launchers', len(self.controller.launchers)) + ' ' + i18n.plural('home.summary.hiddenOnLinux', hidden))
        self._show_placement()

    def _show_placement(self):
        """Show the tray positioning choice, and why launchers open as regular windows when they do."""
        self.integration.refresh()
        preview = bool(os.environ.get('LITTLE_LAUNCHER_PREVIEW_ID'))
        supported = self.integration.supported()
        wanted = self.controller.preferences.data.get('TrayPositioning', True) if supported else self.integration.enabled
        if self.integration.enabled:
            status = i18n.t('linuxDesktop.status.onPreview') if preview else ''
        elif not supported:
            status = i18n.t('linuxDesktop.status.unavailable')
        else:
            status = i18n.t('linuxDesktop.integrationNotLoaded' if wanted else 'linuxDesktop.status.off')
        with QSignalBlocker(self.placement_control):
            self.placement_control.setChecked(wanted)
        self.placement_control.setEnabled(supported)
        self.integration_status.setText(status)
        self.integration_status.setVisible(bool(status))

    def edit_items(self, identifier):
        launcher = self.controller.launcher(identifier)
        if not launcher or not launcher_supported(launcher):
            return
        if launcher.get('Kind', 0) == 1:
            self.configure(identifier)
            return
        if launcher.get('IsShared') and not launcher.get('IsSharedOwner') and not launcher.get('SharedTwoWay'):
            QMessageBox.information(self, i18n.t('launchers.readOnly.title'), i18n.t('launchers.readOnly.message'))
            return
        existing = self.editors.get(identifier)
        if existing:
            existing.show()
            existing.raise_()
            existing.activateWindow()
            return
        editor = ItemsEditor(self.controller, launcher, self)
        self.editors[identifier] = editor
        editor.settings_requested.connect(lambda value, host=editor: self.configure(value, parent=host))
        editor.finished.connect(lambda *_: self.editors.pop(identifier, None))
        editor.show()
        self.items_editor_opened.emit(identifier)

    def configure(self, identifier, parent=None, section=None, setup=False):
        """Open a launcher's settings, which save as they change. ``setup`` is for one that was just added."""
        launcher = self.controller.launcher(identifier)
        if launcher and launcher_supported(launcher):
            dialog = LauncherDialog(launcher, parent or self, controller=self.controller, position_supported=self.integration.supports_launcher(identifier), page_icon=self.page_icon_for(identifier), setup=setup)
            dialog.profile_action_requested.connect(lambda action: self.profile_action_requested.emit(identifier, action, dialog.original.get('WebSharedProfile', False)))
            if section:
                dialog.show_section(section)
            if dialog.exec() == QDialog.Accepted:
                value = dialog.value()
                if value == dialog.original or self.controller.replace_launcher(value, dialog.original):
                    editor = self.editors.get(identifier)
                    if editor and value.get('Kind', 0) == 1:
                        editor.close()
                    elif editor:
                        from copy import deepcopy
                        editor.session.original = deepcopy(value)
                        editor.rebuild()

    def add(self, web):
        """Add a launcher as on Windows: save it, open its settings, then its items when it has any.

        It exists from the start, so closing the settings in any way keeps it.
        """
        name = (i18n.t('launchers.defaultName.web') if web else
                i18n.t('launchers.defaultName.items', number=len(self.controller.launchers) + 1))
        launcher = new_launcher(name, web)
        launcher['ShowTitle'] = True
        if not self.controller.edit(lambda document: document['Launchers'].append(launcher)):
            return
        self.configure(launcher['Id'], setup=True)

        configured = self.controller.launcher(launcher['Id'])
        if configured and configured.get('Kind', 0) != 1:
            self.edit_items(configured['Id'])

    def add_preset(self, preset):
        """Add a ready-made web launcher. Nothing opens: it is complete, and its card and tray icon show it is there."""
        launcher = preset.create(item.get('Name', '') for item in self.controller.launchers)
        self.controller.edit(lambda document: document['Launchers'].append(launcher))

    def remove_launcher(self, identifier):
        launcher = self.controller.launcher(identifier)
        if launcher is None:
            return
        # The name is synced user content, so it must not be interpreted as rich text.
        box = QMessageBox(QMessageBox.Question, i18n.t('launchers.delete.title'),
                          i18n.t('launchers.delete.message', launcher=launcher.get('Name', 'Launcher')), QMessageBox.Yes | QMessageBox.No, self)
        box.setTextFormat(Qt.PlainText)
        # Linux keeps the launcher's device-local browser sessions; say so, as before.
        box.setInformativeText(i18n.t('launchers.delete.sessionsKept'))
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            self.controller.edit(lambda document: document['Launchers'].remove(launcher))

    def add_bookmark(self, identifier, address, title):
        launcher = self.controller.launcher(identifier)
        if launcher is None:
            return
        from copy import deepcopy
        original = deepcopy(launcher)
        dialog = BookmarkDialog(title, address, self)
        if dialog.exec() == QDialog.Accepted:
            value = deepcopy(original)
            value.setdefault('WebBookmarks', []).append(dialog.value())
            self.controller.replace_launcher(value, original)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, i18n.t('system.backup.importLaunchersTitle'), '', i18n.t('launchers.bulk.jsonFiles') + ' (*.json)')
        if not path:
            return
        try:
            self.controller.import_document(json.loads(Path(path).read_text()))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, i18n.t('launchers.bulk.importFailed'), str(error))

    def export_file(self):
        path, _ = QFileDialog.getSaveFileName(self, i18n.t('system.backup.exportLaunchersTitle'), 'launchers.json', i18n.t('launchers.bulk.jsonFiles') + ' (*.json)')
        if path:
            try:
                atomic_write(Path(path), (json.dumps(sync_envelope(pack_icons(self.controller.document,LauncherIcons.glyph_png)), indent=2) + '\n').encode())
            except OSError as error:
                QMessageBox.warning(self, i18n.t('launchers.bulk.exportFailed'), str(error))

    def autostart(self, enabled):
        previous=self.controller.preferences.data.get('StartAtLogin',True)
        try:
            set_autostart(enabled)
            self.controller.preferences.set('StartAtLogin',enabled)
        except (OSError,ValueError) as error:
            try:set_autostart(previous)
            except (OSError,ValueError):pass
            with QSignalBlocker(self.startup_control):self.startup_control.setChecked(previous)
            QMessageBox.warning(self,i18n.t('linuxDesktop.autostartFailed'),str(error))

    def set_placement(self, wanted):
        """Turn tray positioning on or off. A choice KWin refuses is not saved."""
        try:
            self.integration.set_wanted(wanted)
            self.controller.preferences.set('TrayPositioning', wanted)
        except OSError as error:
            self.integration.wanted = self.controller.preferences.data.get('TrayPositioning', True)
            QMessageBox.warning(self, i18n.t('linuxDesktop.title'), str(error))
        self._show_placement()
