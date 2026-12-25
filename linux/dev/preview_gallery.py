"""Render every native Linux surface to PNG files, for the comparison in docs/linux-ui-parity.md.

Runs only inside a private fixture (dev/launch.sh): it needs a display, and never a user's own desktop.
Everything it shows is sample data in a temporary directory. The only request it makes is the
"Our other apps" page's own, for the public catalogue.

    docker exec CONTAINER /work/in-session.sh python3 /source/linux/dev/preview_gallery.py \
        --theme dark --language en-US --output /work/gallery
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget

assert os.environ.get('LITTLE_LAUNCHER_PRIVATE_FIXTURE') == '1' or os.environ.get('XDG_RUNTIME_DIR') == '/tmp/ll-runtime', \
    'Run this only inside the private fixture.'


ICONS = Path('/usr/share/icons/breeze')


def item(name, icon):
    """A shortcut drawn with an icon of the fixture's theme, so no application has to be installed."""
    path = next((path for path in (ICONS / 'apps/48' / (icon + '.svg'), ICONS / 'places/48' / (icon + '.svg')) if path.is_file()), None)
    return {'Name': name, 'Path': '/usr/bin/true', 'IconPath': str(path or '')}


def sample_launchers():
    """The launchers of the Windows Store screenshots, as closely as Linux can show them."""
    everyday = [item(name, icon) for name, icon in (
        ('Text editor', 'accessories-text-editor'), ('Paint', 'kolourpaint'), ('Calculator', 'accessories-calculator'),
        ('Files', 'folder'), ('Screenshot', 'accessories-screenshot-tool'), ('Photos', 'gwenview'),
        ('Clock', 'ktimer'), ('Videos', 'mpv'), ('Browser', 'internet-web-browser'))]
    columns = [{'Name': 'Daily', 'IsGroup': True, 'Children': [
                   item('Mail', 'internet-mail'), item('Calendar', 'office-calendar'), item('Contacts', 'office-address-book'), item('Notes', 'knotes')]},
               {'IsColumnBreak': True, 'Name': '', 'Path': ''},
               {'Name': 'Office', 'IsGroup': True, 'Children': [
                   item('Writer', 'libreoffice-writer'), item('Calc', 'libreoffice-calc'), item('Impress', 'libreoffice-impress'), item('Draw', 'libreoffice-draw')]}]
    bookmarks = [{'Name': 'Subscriptions', 'Url': 'https://example.com/subscriptions'},
                 {'Name': 'Library', 'Url': 'https://example.com/library'}]
    return [
        {'Id': 'everyday', 'Name': 'Everyday', 'Platform': 'linux', 'TrayIconMode': 'Blue', 'ViewMode': 0,
         'IconModeIconsPerRow': 3, 'Items': everyday},
        {'Id': 'admin', 'Name': 'Admin tools', 'Platform': 'linux', 'TrayIconMode': 'Orange', 'ViewMode': 1,
         'ShowTitle': True, 'Items': columns},
        {'Id': 'video', 'Name': 'Video', 'Kind': 1, 'TrayIconMode': 'Red', 'WebHomeUrl': 'https://example.com',
         'WebBookmarks': bookmarks, 'WebSharedProfile': True, 'Items': []},
        {'Id': 'foreign', 'Name': 'Office PC', 'Platform': 'windows', 'TrayIconMode': 'Purple',
         'Items': deepcopy(everyday[:3])},
        {'Id': 'empty', 'Name': 'Launcher 5', 'Platform': 'linux', 'ShowTitle': True, 'Items': []},
    ]


def use_desktop_colors(theme):
    """Give this process its own KDE colour scheme, as a user's light or dark desktop would."""
    configuration = Path(tempfile.mkdtemp(prefix='gallery-config-'))
    scheme = Path('/usr/share/color-schemes') / ('BreezeDark.colors' if theme == 'dark' else 'BreezeLight.colors')
    icons = 'breeze-dark' if theme == 'dark' else 'breeze'
    (configuration / 'kdeglobals').write_text(scheme.read_text() + f'\n[Icons]\nTheme={icons}\n')
    os.environ['XDG_CONFIG_HOME'] = str(configuration)
    # What a real Plasma session sets, and what Qt needs before it reads those colours.
    os.environ.setdefault('KDE_SESSION_VERSION', '6')


def settle(app, milliseconds=250):
    """Let layouts, timers and icon loads finish before a picture is taken."""
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()
    app.processEvents()


class Gallery:
    """Shows one surface at a time and saves what it draws."""

    def __init__(self, app, output):
        self.app = app
        self.output = output
        output.mkdir(parents=True, exist_ok=True)

    def save(self, widget: QWidget, name, size=None):
        if size:
            widget.resize(*size)
        widget.show()
        settle(self.app)
        widget.grab().save(str(self.output / (name + '.png')))
        print(name, flush=True)

    def dialog(self, widget, name, size=None):
        self.save(widget, name, size)
        widget.hide()
        widget.deleteLater()


def bookmark_picker(directory):
    """The bookmark import with a small synthetic browser file."""
    from little_launcher.bookmark_picker import BookmarkPicker
    from little_launcher.browser_bookmarks import BookmarkSource
    pages = [{'type': 'url', 'name': name, 'url': 'https://example.com/' + name.lower()} for name in ('Wiki', 'Mail')]
    source = directory / 'Bookmarks'
    source.write_text(json.dumps({'roots': {'bar': {'type': 'folder', 'name': 'Work', 'children': pages}}}))
    return BookmarkPicker(catalog=[BookmarkSource('Example Browser', 'Default', source)], multiple=True)


class StubBrowser(QObject):
    """Answers the extensions window's request without a web engine."""
    extensions_state = Signal(dict)

    def send(self, message):
        """Reply with one enabled and one disabled extension."""
        entries = [{'name': name, 'version': '1.0', 'path': name, 'enabled': name == 'Reader'} for name in ('Reader', 'Notes')]
        QTimer.singleShot(0, self, lambda: self.extensions_state.emit({'id': message['launcher']['Id'], 'entries': entries}))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--theme', choices=('light', 'dark'), default='dark')
    parser.add_argument('--language', default='en-US')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', default='', help='Only surfaces whose name contains this text')
    options = parser.parse_args()

    use_desktop_colors(options.theme)
    app = QApplication([])
    app.setApplicationName('little-launcher')
    app.setDesktopFileName('io.github.RyanEwen.LittleLauncher')
    from little_launcher import i18n
    from little_launcher.app_style import AppStyle
    AppStyle(app)
    from little_launcher.anchor_picker import AnchorPicker
    from little_launcher.controller import LauncherController
    from little_launcher.desktop import DesktopIntegration, ICON
    from little_launcher.editor import ItemsEditor
    from little_launcher.extensions_page import ExtensionsDialog
    from little_launcher.flyout import ShortcutFlyout
    from little_launcher.forms import BookmarkDialog, NameDialog, ShortcutDialog
    from little_launcher.icon_picker import IconPicker
    from little_launcher.launcher_settings import LauncherDialog
    from little_launcher.settings import SettingsWindow
    app.setWindowIcon(QIcon(str(ICON)))

    directory = Path(tempfile.mkdtemp(prefix='gallery-'))
    controller = LauncherController(directory)
    controller.preferences.set('Language', options.language)
    controller.preferences.set('CheckForUpdatesAutomatically', False)
    controller.preferences.set('DisabledLauncherIds', ['video'])
    i18n.configure(lambda: controller.preferences.data.get('Language'), lambda: [])
    controller.edit(lambda document: document['Launchers'].extend(sample_launchers()))

    gallery = Gallery(app, options.output)
    wanted = lambda name: options.only in name
    settings = SettingsWindow(controller, DesktopIntegration())
    settings.sync.check_account = lambda: None
    settings.resize(980, 700)
    for key in settings.navigation.keys():
        if wanted('page-' + key):
            settings.go_to(key)
            if key == 'other-apps':
                settle(app, 2500)  # A first visit shows the bundled list only after this wait.
            gallery.save(settings, 'page-' + key)
    for key in ('launchers', 'other-apps'):
        if wanted('narrow-' + key):
            settings.go_to(key)
            gallery.save(settings, 'narrow-' + key, (620, 600))
    settings.hide()

    controller.preferences.set('DisabledLauncherIds', [])  # The extensions window lists enabled web launchers.
    stub_browser = StubBrowser()
    launcher = controller.launcher
    surfaces = {
        'settings-shortcuts': lambda: LauncherDialog(launcher('everyday'), controller=controller),
        'settings-web': lambda: LauncherDialog(launcher('video'), controller=controller),
        'item-add': lambda: ShortcutDialog(),
        'item-edit': lambda: ShortcutDialog(launcher('everyday')['Items'][0]),
        'item-website': lambda: ShortcutDialog({'Name': 'Example', 'Path': 'https://example.com', 'IsWebsite': True}),
        'icon-picker': lambda: IconPicker(launcher('everyday')),
        'anchor-picker': lambda: AnchorPicker(0),
        'name-prompt': lambda: NameDialog(i18n.t('items.addGroup')),
        'import-bookmarks': lambda: bookmark_picker(directory),
        'extensions': lambda: ExtensionsDialog(controller, stub_browser),
        'bookmark': lambda: BookmarkDialog('Example', 'https://example.com'),
        'editor-icons': lambda: ItemsEditor(controller, launcher('everyday')),
        'editor-empty': lambda: ItemsEditor(controller, launcher('empty')),
        'settings-new': lambda: LauncherDialog(launcher('empty'), controller=controller, setup=True),
        'editor-list': lambda: ItemsEditor(controller, launcher('admin')),
        'flyout-icons': lambda: ShortcutFlyout(launcher('everyday'), [600, 600], controller=controller),
        'flyout-list': lambda: ShortcutFlyout(launcher('admin'), [600, 600], controller=controller),
        'window-list': lambda: ShortcutFlyout(launcher('admin'), None, controller=controller),
    }
    for name, build in surfaces.items():
        if not wanted(name):
            continue
        widget = build()
        if name == 'settings-web':
            for _, header, _ in widget.section_widgets.values():
                header.setChecked(True)
            widget.resize(560, 1750)
        gallery.dialog(widget, name)
    app.quit()


if __name__ == '__main__':
    main()
