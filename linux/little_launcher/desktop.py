"""User-scoped desktop setup, native icons, and launch execution without a shell."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess

from PySide6.QtCore import QEvent, QFileInfo, QLibraryInfo, QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QFileIconProvider

from . import i18n
from .storage import atomic_write
from .catalog import DesktopCatalog
from .icon_glyphs import glyph_icon
from .menu_entries import is_in_menu_already
from .portable_icons import is_local_file

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / 'resources' / 'little-launcher.png'


def item_icon(item):
    """Use native theme/application icons, falling back safely from foreign cached paths."""
    custom = item.get('IconPath') or ''
    if is_local_file(custom):
        icon=QIcon(custom)
        if not icon.isNull():return icon
    glyph=item.get('IconGlyph','')
    glyph={'Globe24':'\ue774','Open24':'\ue8e5'}.get(glyph,glyph) if isinstance(glyph,str) else ''
    if glyph:
        icon=glyph_icon('Glyph:'+glyph,item.get('IconColor'))
        if icon is not None:return icon
    if item.get('IsWebsite'):
        return QIcon.fromTheme('internet-web-browser', QIcon(str(ICON)))
    target = item.get('Path', '')
    if target.endswith('.desktop'):
        entry = desktop_entry(target)
        if entry:
            return QIcon.fromTheme(entry.get('Icon', ''), QIcon(str(ICON)))
    if target and os.path.exists(target):
        icon = QFileIconProvider().icon(QFileInfo(target))
        if not icon.isNull():
            return icon
    return QIcon.fromTheme('application-x-executable', QIcon(str(ICON)))


def desktop_entry(identifier):
    """Resolve an installed desktop ID from standard XDG application directories."""
    return DesktopCatalog().resolve(identifier)


def launch_item(item):
    """Launch a URL, desktop ID, executable, or file without shell interpolation."""
    target = str(item.get('Path', ''))
    if item.get('IsWebsite'):
        url = QUrl(target)
        if url.scheme() not in ('http', 'https') or not url.host():
            raise ValueError(i18n.t('linuxDesktop.launch.invalidWebsite'))
        if not QDesktopServices.openUrl(url):
            raise OSError(i18n.t('linuxDesktop.launch.browserFailed'))
        return
    if target.endswith('.desktop'):
        if item.get('Arguments'):
            raise ValueError(i18n.t('linuxDesktop.launch.desktopEntryArguments'))
        entry = desktop_entry(target)
        if not entry:
            raise FileNotFoundError(i18n.t('linuxDesktop.launch.notInstalled'))
        launcher = shutil.which('gio')
        if launcher:
            command = [launcher, 'launch', entry['_path']]
        else:
            launcher = shutil.which('gtk-launch')
            if not launcher or Path(target).is_absolute():
                raise OSError(i18n.t('linuxDesktop.launch.needsGio'))
            command = [launcher, target.removesuffix('.desktop')]

    else:
        executable = shutil.which(target) if not Path(target).is_absolute() else target
        if not executable or not os.path.exists(executable):
            raise FileNotFoundError(i18n.t('linuxDesktop.launch.targetMissing'))
        if Path(executable).is_dir() or not os.access(executable, os.X_OK):
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(executable)):
                raise OSError(i18n.t('linuxDesktop.launch.noHandler'))
            return
        command = [executable, *shlex.split(item.get('Arguments', ''))]
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def desktop_executable():
    """AppImage runtime mounts are temporary; user entries must address the stable image file."""
    value=os.environ.get('APPIMAGE')
    if value:
        path=Path(value)
        if not path.is_absolute() or not path.is_file():raise OSError(i18n.t('linuxDesktop.appImageUnavailable'))
        return path
    return ROOT/'bin/little-launcher'


def desktop_argument(path):
    value=str(path)
    if any(ord(character)<32 for character in value):raise ValueError(i18n.t('linuxDesktop.pathControlCharacters'))
    value=value.replace('\\','\\\\')
    for character in (chr(34),chr(96),chr(36)):value=value.replace(character,'\\'+character)
    return chr(34)+value.replace('\\','\\\\').replace('%','%%')+chr(34)


def register_appimage():
    """Register only this user's app entry/icon; no OS package or KWin modification.

    When an AppImage manager already put the app in the menu, this entry is hidden instead of left out. The
    manager's may not say which windows are its own, and KDE would then tie them to the entry inside the AppImage's
    temporary mount. Without StartupWMClass the hidden entry leaves the windows to the manager's where that does say it.
    """
    if not os.environ.get('APPIMAGE'):return
    data=Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))
    icon=data/'icons/hicolor/256x256/apps/io.github.RyanEwen.LittleLauncher.png'
    atomic_write(icon,ICON.read_bytes())
    content=('[Desktop Entry]\nType=Application\nName=Little Launcher\n'
             f'Exec={desktop_argument(desktop_executable())}\n'
             'Icon=io.github.RyanEwen.LittleLauncher\nTerminal=false\nCategories=Utility;\n'
             'StartupWMClass=io.github.RyanEwen.LittleLauncher\n')
    own,web_name='io.github.RyanEwen.LittleLauncher.desktop','io.github.RyanEwen.LittleLauncher.Web.desktop'
    main=content
    if is_in_menu_already((own,web_name),data/'applications',desktop_executable()):
        main=content.replace('StartupWMClass=io.github.RyanEwen.LittleLauncher\n','NoDisplay=true\n')
    atomic_write(data/'applications'/own,main.encode())
    web=content.replace('Name=Little Launcher\n','Name=Little Launcher Web\n').replace('StartupWMClass=io.github.RyanEwen.LittleLauncher\n','StartupWMClass=io.github.RyanEwen.LittleLauncher.Web\n')+'NoDisplay=true\n'
    atomic_write(data/'applications'/web_name,web.encode())


def set_autostart(enabled):
    """Manage only this app's user autostart entry, preserving an explicit off choice."""
    directory = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'autostart'
    path = directory / 'little-launcher.desktop'
    if not enabled:
        path.unlink(missing_ok=True)
        return
    content = ('[Desktop Entry]\nType=Application\nName=Little Launcher\n'
               f'Exec={desktop_argument(desktop_executable())} --background\nIcon=io.github.RyanEwen.LittleLauncher\nTerminal=false\n'
               'X-GNOME-Autostart-enabled=true\n')
    atomic_write(path, content.encode())


def prepare_desktop_environment():
    """Desktop launch tools can omit the version xdg-open needs for current KDE routing."""
    if 'KDE' in os.environ.get('XDG_CURRENT_DESKTOP','').upper().split(':'):
        os.environ.setdefault('KDE_SESSION_VERSION','6')


def native_tray_coordinates():
    """Plasma's default Wayland SNI coordinates are native pixels for Xwayland compatibility."""
    if 'KDE' not in os.environ.get('XDG_CURRENT_DESKTOP', '') or os.environ.get('XDG_SESSION_TYPE') != 'wayland':
        return False
    import configparser
    config = configparser.ConfigParser(interpolation=None, strict=False)
    config.read(Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'kdeglobals')
    return config.get('KScreen', 'XwaylandClientsScale', fallback='true').lower() != 'false'


class DesktopIntegration:
    """Place flyouts beside their tray icons on KDE, where only the compositor may position a window.

    A small KWin script does it, for this app's own windows. It is loaded while the app runs and the user wants
    it, and nothing of it stays in the desktop's settings. ``enabled`` says whether KWin has it now.
    """

    SCRIPT_ID = 'little-launcher'
    RELEASE_ID = 'little-launcher-release'

    def __init__(self):
        self.qdbus = self._find_qdbus()
        self.enabled = False
        self.wanted = False
        self.refresh()

    @staticmethod
    def supported():
        """Whether this desktop can do it. A preview on somebody's desktop never loads the app's own script."""
        return ('KDE' in os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':')
                and not os.environ.get('LITTLE_LAUNCHER_PREVIEW_ID'))

    @staticmethod
    def _data():
        return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share'))

    def _script_file(self):
        """KWin reads a file, and it cannot be one inside the AppImage's temporary mount."""
        return self._data() / 'io.github.RyanEwen.LittleLauncher' / 'kwin-flyouts.js'

    @staticmethod
    def _find_qdbus():
        """Use the distro Qt tools directory when KDE's command is outside PATH."""
        for name in ('qdbus6', 'qdbus-qt6', 'qdbus'):
            executable = shutil.which(name)
            if executable:
                return executable
        qt_bin = Path(QLibraryInfo.path(QLibraryInfo.BinariesPath))
        for name in ('qdbus', 'qdbus-qt6'):
            executable = qt_bin / name
            if executable.is_file() and os.access(executable, os.X_OK):
                return str(executable)
        bundled=Path(os.environ.get('APPDIR','/nonexistent'))/'usr/bin/qdbus6'
        return str(bundled) if bundled.is_file() and os.access(bundled,os.X_OK) else None

    def _call(self, *arguments):
        if not self.qdbus:
            raise OSError(i18n.t('linuxDesktop.qdbusMissing'))
        return subprocess.run([self.qdbus, *arguments], check=True, capture_output=True,
                              text=True, timeout=5).stdout.strip()

    def _scripting(self, method, *arguments):
        return self._call('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting.' + method, *arguments)

    def _is_loaded(self):
        try:
            return self._scripting('isScriptLoaded', self.SCRIPT_ID) == 'true'
        except (OSError, subprocess.SubprocessError):
            return False

    def refresh(self):
        """Read the current state, and load the script again after KWin restarted and forgot it."""
        self.enabled = self._is_loaded()
        if self.wanted and not self.enabled:
            try:
                self.enable()
            except (OSError, subprocess.SubprocessError):
                pass  # Launchers open as regular windows, and Settings says so.

    def supports_launcher(self, identifier):
        """Report this integration's current per-launcher placement capability."""
        return self.enabled

    def set_wanted(self, wanted):
        """Follow the user's choice. Raises OSError when KWin does not take the script."""
        self.wanted = wanted and self.supported()
        if self.wanted:
            self.enable()
        elif self.supported():
            placed = self.enabled
            self.disable()
            if placed:
                self._release_windows()

    def enable(self):
        """Load this version's script, replacing one left by an earlier version or an unclean exit."""
        if 'KDE' not in os.environ.get('XDG_CURRENT_DESKTOP', ''):
            raise OSError(i18n.t('linuxDesktop.gnomeUnavailable'))
        self._remove_installed_script()
        self._end_release()
        atomic_write(self._script_file(), (ROOT / 'desktop/kwin/main.js').read_bytes())
        try:
            if self._is_loaded():
                self._scripting('unloadScript', self.SCRIPT_ID)
            self._scripting('loadScript', str(self._script_file()), self.SCRIPT_ID)
            self._scripting('start')
        except subprocess.SubprocessError as error:
            raise OSError(i18n.t('linuxDesktop.integrationNotLoaded')) from error
        self.enabled = self._is_loaded()
        if not self.enabled:
            raise OSError(i18n.t('linuxDesktop.integrationNotLoaded'))

    def disable(self):
        """Take the script out of KWin and remove its file."""
        self._remove_installed_script()
        try:
            if self._is_loaded():
                self._scripting('unloadScript', self.SCRIPT_ID)
            self._script_file().unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError):
            pass  # KWin forgets it at the next sign-in.
        self.enabled = self._is_loaded()

    def _release_file(self):
        return self._script_file().with_name('kwin-release.js')

    def _release_windows(self):
        """Let KWin treat this app's open windows as ordinary ones again; unloading the script does not.

        KWin reads the file a moment later, so it stays until positioning is turned on again or the app ends.
        """
        try:
            atomic_write(self._release_file(), (ROOT / 'desktop/kwin/release.js').read_bytes())
            self._scripting('loadScript', str(self._release_file()), self.RELEASE_ID)
            self._scripting('start')
        except (OSError, subprocess.SubprocessError):
            pass  # A window that was kept above stays so until it is closed.

    def _end_release(self):
        """Clean up after ``_release_windows``, when it ran."""
        if not self._release_file().is_file():
            return
        try:
            self._scripting('unloadScript', self.RELEASE_ID)
            self._release_file().unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError):
            pass

    def close(self):
        """The app ends, so its scripts go too."""
        if self.wanted:
            self.disable()
        self._end_release()

    def _remove_installed_script(self):
        """Versions up to 1.46 installed the script into the desktop's settings, where it outlived the app."""
        directory = self._data() / 'kwin/scripts' / self.SCRIPT_ID
        if not directory.is_dir():
            return
        writer = shutil.which('kwriteconfig6')
        try:
            if writer:
                subprocess.run([writer, '--file', 'kwinrc', '--group', 'Plugins', '--key',
                                self.SCRIPT_ID + 'Enabled', '--delete'], check=True, timeout=5)
            for relative in ('contents/code/main.js', 'metadata.json'):
                (directory / relative).unlink(missing_ok=True)
            for folder in (directory / 'contents/code', directory / 'contents', directory):
                folder.rmdir()
        except (OSError, subprocess.SubprocessError):
            pass  # Harmless when left: the script this version loads takes its place.


def native_theme():
    """Send the actual desktop palette/font to browser chrome, not merely light/dark state."""
    app = QApplication.instance()
    palette = app.palette()
    return {'window': palette.window().color().name(), 'text': palette.windowText().color().name(),
            'base': palette.base().color().name(), 'button': palette.button().color().name(),
            'highlight': palette.highlight().color().name(), 'font': app.font().family(),
            'fontSize': app.font().pointSizeF(), 'style': app.style().objectName(),
            'iconTheme': QIcon.themeName(),
            'dark': palette.window().color().lightnessF() < 0.5}


class NativeThemeMonitor(QObject):
    """Notify browser chrome after Qt has applied a desktop font, palette, or style change."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.last_theme = native_theme()
        self.timer.timeout.connect(self._publish)

    def _publish(self):
        theme = native_theme()
        if theme != self.last_theme:
            self.last_theme = theme
            self.changed.emit()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.ApplicationPaletteChange, QEvent.ApplicationFontChange, QEvent.StyleChange, QEvent.ThemeChange):
            self.timer.start(0)
        return False


def application_version():
    """Read the packaged value or repository's single version source, without a second pin."""
    version_file = ROOT / 'VERSION'
    if version_file.is_file():
        return version_file.read_text().strip()
    import xml.etree.ElementTree as ET
    try:
        return ET.parse(ROOT.parent / 'Directory.Build.props').findtext('.//Version') or 'development'
    except (OSError, ET.ParseError):
        return 'development'
