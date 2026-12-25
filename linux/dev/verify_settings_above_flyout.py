"""In the private compositor: a launcher's settings stay above its pinned web flyout, but not above other applications.

Uses a real web flyout and settings dialog with synthetic data; no host bus or display access.
"""
import asyncio
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys
import tempfile
import threading

assert os.environ.get('XDG_RUNTIME_DIR') == '/tmp/ll-runtime'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, method
from little_launcher.browser import BrowserHost
from little_launcher.controller import LauncherController
from little_launcher.desktop import DesktopIntegration
from little_launcher.settings import SettingsWindow
from little_launcher.web_presets import WebPreset

APP = 'io.github.RyanEwen.LittleLauncher'
observations = []
ready = threading.Event()


class Observer(ServiceInterface):
    def __init__(self):
        super().__init__('org.littlelauncher.Fixture')

    @method()
    def Record(self, value: 's'):
        observations.append(json.loads(value))


async def observe():
    bus = await MessageBus().connect()
    bus.export('/Fixture', Observer())
    await bus.request_name('org.littlelauncher.Fixture')
    ready.set()
    await asyncio.Future()


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(b'<title>Fixture</title>Fixture page')

    def log_message(self, *_):
        pass


def in_kwin(source, name='ll-settings-observer'):
    """Run one piece of script inside the compositor."""
    path = Path('/work') / (name + '.js')
    path.write_text(source)
    integration._call('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting.unloadScript', name)
    integration._call('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting.loadScript', str(path), name)
    integration._call('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting.start')


def sample():
    in_kwin('''var rows = workspace.stackingOrder.filter(w => String(w.resourceClass).indexOf('%s') === 0 || w.caption === 'Foreign')
.map(w => ({kind: w.caption === 'Foreign' ? 'foreign' : String(w.resourceClass).endsWith('.Web') ? 'flyout' : w.modal ? 'settings' : 'other',
above: w.keepAbove, title: w.caption.slice(0, 24), active: w === workspace.activeWindow}));
callDBus('org.littlelauncher.Fixture', '/Fixture', 'org.littlelauncher.Fixture', 'Record', JSON.stringify(rows));''' % APP)


def activate(test):
    in_kwin(f'var found = workspace.windowList().find(w => {test}); if (found) workspace.activeWindow = found;', 'll-settings-activate')


threading.Thread(target=lambda: asyncio.run(observe()), daemon=True).start()
assert ready.wait(5)
server = HTTPServer(('127.0.0.1', 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
app = QApplication([])
app.setDesktopFileName(APP)
app.setQuitOnLastWindowClosed(False)
integration = DesktopIntegration()
integration.enable()
directory = Path(tempfile.mkdtemp())
controller = LauncherController(directory)
launcher = WebPreset('Fixture', f'http://127.0.0.1:{server.server_port}/', 700, 500).create([])
launcher.update(WebHiddenPolicy=0, WebPinFlyout=True)  # Pinned, so it stays open for the whole run.
controller.edit(lambda document: document['Launchers'].append(launcher))
browser = BrowserHost(directory)
settings = SettingsWindow(controller, integration)
settings.show()  # With it open, KWin sees the settings as a dialog, and the flyout stays.
foreign = []


def show_foreign():
    """A window of another application: a separate process, so nothing ties it to the launcher."""
    import subprocess
    foreign.append(subprocess.Popen([sys.executable, '-c', 'from PySide6.QtWidgets import *; a = QApplication([]); '
                                     'w = QLabel("x"); w.setWindowTitle("Foreign"); w.resize(300, 200); w.show(); a.exec()']))


steps = [
    (0, lambda: browser.show(launcher, [900, 700])), (4000, sample),
    (4500, lambda: settings.configure(launcher['Id'])), (6000, sample),
    (6500, lambda: activate("String(w.resourceClass).endsWith('.Web')")), (7200, sample),
    (7700, show_foreign), (9500, lambda: activate("w.caption === 'Foreign'")), (10200, sample),
    (10700, lambda: activate("String(w.resourceClass).endsWith('.Web')")), (11400, sample),
    (11900, lambda: integration.set_wanted(False)), (12900, sample),
]
for delay, step in steps:
    QTimer.singleShot(delay, step)


def finish():
    browser.process.kill()
    for process in foreign:
        process.kill()
    integration.close()
    names = ['flyout open', 'settings opened', 'flyout clicked', 'another application clicked', 'flyout clicked again', 'positioning turned off']
    result = dict(zip(names, observations))
    print(json.dumps(result, indent=1), flush=True)

    def top(name):
        return result.get(name, [{'kind': 'nothing observed'}])[-1]['kind']

    def kept_above(name):
        return any(row['above'] for row in result.get(name, []) if row['kind'] == 'settings')
    order = [row['kind'] for row in result.get('another application clicked', [])]
    correct = (len(result) == len(names)
               and top('settings opened') == top('flyout clicked') == top('flyout clicked again') == 'settings'
               and order.index('foreign') > order.index('settings') and not kept_above('another application clicked')
               and kept_above('flyout clicked again') and not kept_above('positioning turned off'))
    print('PASS' if correct else 'FAIL', flush=True)
    os._exit(0 if correct else 1)


QTimer.singleShot(13800, finish)
app.exec()
