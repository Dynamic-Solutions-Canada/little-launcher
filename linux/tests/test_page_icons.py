import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication
    from little_launcher.browser import BrowserHost
    from little_launcher.icons import LauncherIcons
    from little_launcher.page_icons import same_site
    HAS_QT = True
except ImportError:
    HAS_QT = False


def picture(color, width):
    image = QImage(width, width, QImage.Format_ARGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, 'PNG')
    return bytes(buffer.data())


@unittest.skipUnless(HAS_QT, 'PySide6 is required')
class PageIconTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(setattr, LauncherIcons, 'page_icons', None)
        self.host = BrowserHost(Path(temporary.name))
        self.launcher = {'Id': 'web', 'Kind': 1, 'WebHomeUrl': 'https://example.com/'}
        self.host.launchers = {'web': self.launcher}
        self.changes = []
        self.host.launcher_icon_changed.connect(lambda: self.changes.append(1))

    def visit(self, color, width, url='https://www.example.com/inbox', identifier='web'):
        self.host._message({'type': 'page-icon', 'id': identifier, 'url': url,
                            'imageBase64': base64.b64encode(picture(color, width)).decode()})

    def shown(self, launcher=None):
        icon = LauncherIcons.resolve(launcher or self.launcher)
        return icon.pixmap(16, 16).toImage().pixelColor(8, 8).name()

    def test_a_visit_gives_the_launcher_its_site_icon_and_only_better_ones_replace_it(self):
        self.visit('#112233', 32)
        self.assertEqual((self.shown(), len(self.changes)), ('#112233', 1))
        self.visit('#445566', 16)  # Smaller.
        self.visit('#445566', 32)  # Same size, such as an unread badge.
        self.assertEqual((self.shown(), len(self.changes)), ('#112233', 1))
        self.visit('#778899', 48)
        self.assertEqual(self.shown(), '#778899')

        for path in self.host.stored_icons.directory.iterdir():
            os.utime(path, (0, 0))
        self.visit('#aabbcc', 48)  # The same size again, more than a week later.
        self.assertEqual(self.shown(), '#aabbcc')

    def test_a_chosen_icon_another_site_and_a_changed_address_are_left_alone(self):
        self.visit('#112233', 32, url='https://accounts.example.org/')
        self.assertEqual(self.changes, [])
        self.visit('#112233', 32)
        self.assertNotEqual(self.shown({**self.launcher, 'TrayIconMode': 'Red'}), '#112233')
        moved = {**self.launcher, 'WebHomeUrl': 'https://other.example/'}
        self.assertNotEqual(self.shown(moved), '#112233')
        self.host.stored_icons.prune([moved])
        self.assertEqual(list(self.host.stored_icons.directory.iterdir()), [])

    def test_a_file_that_cannot_be_used_or_deleted_is_ignored(self):
        self.visit('#112233', 32)
        store = self.host.stored_icons
        with patch.object(Path, 'read_bytes', side_effect=PermissionError):
            self.assertIsNone(store.icon(self.launcher))
        with patch.object(Path, 'unlink', side_effect=OSError):
            store.prune([])
        self.assertIsNotNone(store.icon(self.launcher))

    def test_a_website_shortcut_window_stores_nothing(self):
        self.host.launchers['shortcut-1'] = {**self.launcher, 'Id': 'shortcut-1'}
        self.visit('#112233', 32, identifier='shortcut-1')
        self.assertFalse(self.host.stored_icons.directory.exists())

    def test_same_site_matches_the_browser_rule(self):
        self.assertTrue(same_site('http://example.com', 'https://www.example.com/'))
        self.assertFalse(same_site('https://example.com', 'http://example.com/'))
        self.assertFalse(same_site('https://example.com:8443', 'https://example.com/'))
        self.assertFalse(same_site('https://mail.example.com', 'https://accounts.example.com/'))


if __name__ == '__main__':
    unittest.main()
