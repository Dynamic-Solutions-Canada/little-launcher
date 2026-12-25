"""The "Our other apps" page: catalogue validation, link choice, offline behaviour and the cards."""
import http.server
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from little_launcher import i18n
from little_launcher.promo_catalog import CatalogCopy, CatalogError, bundled_directory, is_web_link, parse_catalog

try:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication, QPushButton
    from little_launcher import promo_feed
    from little_launcher.other_apps_page import MINIMUM_TEXT_WIDTH, OtherAppsPage
    from little_launcher.promo_feed import PromotedAppsFeed
    HAS_QT = True
except ImportError:
    HAS_QT = False

STORE_LINK = 'https://apps.microsoft.com/detail/EXAMPLE'


def entry(app_id='example', **changes):
    """A valid Microsoft Store entry, with some fields replaced."""
    value = {'appId': app_id, 'name': app_id.title(), 'blurb': 'English text.', 'blurbs': {'fr-FR': 'Texte français.'},
             'icon': app_id + '.png', 'destination': 'ms-windows-store://pdp/?ProductId=EXAMPLE', 'actionLabel': 'View in Store',
             'links': [{'platform': 'Windows', 'url': STORE_LINK, 'label': 'Microsoft Store'}]}
    value.update(changes)
    return value


def manifest(*entries):
    return json.dumps({'apps': list(entries)}).encode()


def language(identity):
    i18n.configure(lambda: identity, lambda: [])


class CatalogTests(unittest.TestCase):
    def setUp(self):
        language('en-US')
        self.addCleanup(i18n.configure, lambda: None, lambda: [])

    def only(self, **changes):
        apps = parse_catalog(manifest(entry(**changes)))
        self.assertEqual(len(apps), 1)
        return apps[0]

    def test_bundled_catalogue_is_valid_complete_and_never_lists_this_app(self):
        copy_ = CatalogCopy(bundled_directory())
        apps = copy_.apps()
        listed = [row['appId'] for row in json.loads(copy_.manifest())['apps']]
        self.assertIn('little-launcher', listed)
        self.assertEqual([app.app_id for app in apps], [name for name in listed if name != 'little-launcher'])
        for app in apps:
            self.assertTrue(copy_.icon(app.icon).is_file(), app.icon)
            self.assertTrue(app.url.startswith('https://'), app.url)

    def test_link_prefers_linux_then_web_destination_then_website_then_the_store_page(self):
        linux = {'url': 'https://example.com/linux', 'label': 'Get the AppImage'}
        web = 'https://example.com/'
        self.assertEqual(self.only(linux=linux, destination=web).url, linux['url'])
        self.assertEqual(self.only(linux=linux).button_text(), 'Get the AppImage')
        self.assertEqual(self.only(destination=web).url, web)
        website = {'platform': 'Web', 'url': 'https://app.example.com', 'label': 'Web app'}
        store = {'platform': 'Windows', 'url': STORE_LINK, 'label': 'Microsoft Store'}
        both = self.only(links=[store, website])
        self.assertEqual((both.url, both.button_text()), (website['url'], 'Visit website'))
        self.assertEqual(self.only(links=[store, website], destination=web).url, web)
        self.assertEqual(self.only(destination=web, actionLabel='View in Store').button_text(), 'Visit website')
        self.assertEqual(self.only(destination=STORE_LINK, actionLabel='Open').button_text(), 'View in Store')
        self.assertEqual(self.only().url, STORE_LINK)
        self.assertEqual(self.only().button_text(), 'View in Store')

    def test_unusable_linux_object_falls_back_instead_of_rejecting(self):
        for linux in (None, 'x', [], {}, {'url': 'http://example.com', 'label': 'x'}, {'url': 'https://example.com', 'label': ' '},
                      {'url': 'ms-windows-store://pdp', 'label': 'x'}):
            self.assertEqual(self.only(linux=linux).url, STORE_LINK, linux)

    def test_app_without_anything_linux_can_open_is_left_out(self):
        android = [{'platform': 'Android', 'url': 'https://play.google.com/store/apps/details?id=x', 'label': 'Google Play'}]
        self.assertEqual(parse_catalog(manifest(entry(links=android))), [])

    def test_only_plain_https_addresses_are_links(self):
        self.assertTrue(is_web_link('https://example.com/a?b=c'))
        for value in ('http://example.com', 'https://', 'https://user@example.com', 'https://u:p@example.com', 'https://[bad',
                      'file:///etc/passwd', 'javascript:alert(1)', 'https://exa mple.com', 'https://example.com/\n', '', None, 5):
            self.assertFalse(is_web_link(value), value)

    def test_malformed_catalogues_are_rejected_whole(self):
        good = entry()
        for broken in (b'', b'{', b'[]', b'{"apps": []}', b'\xff', manifest(good, good), manifest(good, 'text'),
                       manifest(entry(name=' ')), manifest(entry(icon='../evil.png')), manifest(entry(icon='a.svg')),
                       manifest(entry(links=[])), manifest(entry(links=[{'platform': 'Linux', 'url': STORE_LINK, 'label': 'x'}])),
                       manifest(entry(links=[{'platform': 'Web', 'url': 'http://example.com', 'label': 'x'}])),
                       b' ' * (1024 * 1024 + 1)):
            with self.assertRaises(CatalogError, msg=broken[:60]):
                parse_catalog(broken)

    def test_description_and_known_labels_follow_the_interface_language(self):
        app = self.only()
        language('fr-CA')
        self.assertEqual(app.description(), 'Texte français.')
        self.assertEqual(app.button_text(), 'Voir dans le Store')
        language('ja-JP')
        self.assertEqual(app.description(), 'English text.')
        self.assertEqual(self.only(blurbs='broken').description(), 'English text.')

    def test_wording_matches_the_windows_page(self):
        source = (Path(__file__).resolve().parents[2] / 'external/promo/Views/PromoLocalization.cs').read_text(encoding='utf-8')
        for catalog in set(i18n.CATALOGS.values()):
            texts = i18n.read_catalog(catalog)
            self.assertIn('kit.nav.other-apps', texts)
            for key in ('subtitle', 'viewInStore', 'visitWebsite', 'open'):
                self.assertIn('"' + texts['linuxOtherApps.' + key] + '"', source, (catalog, key))


class CopyTests(unittest.TestCase):
    def test_saved_copy_reads_back_and_a_damaged_one_is_ignored(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_ = CatalogCopy(Path(temporary) / 'nested')
            self.assertIsNone(copy_.apps())
            copy_.save(manifest(entry()), {'example.png': b'png'})
            self.assertEqual([app.app_id for app in copy_.apps()], ['example'])
            self.assertEqual(copy_.icon('example.png').read_bytes(), b'png')
            (copy_.directory / 'apps.json').write_text('{')
            self.assertIsNone(copy_.apps())


@unittest.skipUnless(HAS_QT, 'Native page checks require Qt')
class FeedTests(unittest.TestCase):
    """The real downloader against a local server; the public catalogue is never contacted."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        image = QImage(16, 16, QImage.Format_ARGB32)
        image.fill(0xff119944)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        image.save(buffer, 'PNG')
        cls.png = bytes(buffer.data())

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                cls.requests.append((self.path, self.headers.get('Cookie'), self.headers.get('Authorization')))
                body = cls.files.get(self.path)
                self.send_response(200 if body is not None else 404)
                self.send_header('Content-Length', str(len(body or b'')))
                self.send_header('Set-Cookie', 'track=1')
                self.end_headers()
                self.wfile.write(body or b'')

        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/catalog/apps.json'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / 'cache'
        bundled = Path(temporary.name) / 'bundled'
        CatalogCopy(bundled).save(manifest(entry('bundled')), {'bundled.png': self.png})
        type(self).requests = []
        type(self).files = {'/catalog/apps.json': manifest(entry('online')), '/catalog/online.png': self.png}
        self.shown = []
        self.bundled = bundled
        self.feed = self.new_feed()

    def new_feed(self):
        feed = PromotedAppsFeed(self.directory, url=self.url, bundled=self.bundled)
        feed.changed.connect(lambda apps, _: self.shown.append([app.app_id for app in apps]))
        return feed

    def refresh(self, feed=None):
        """Open the page and wait until that refresh has ended."""
        feed = feed or self.feed
        feed.open()
        deadline = time.monotonic() + 8
        while feed.refreshing and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.002)
        self.assertFalse(feed.refreshing)

    def test_first_visit_online_shows_and_keeps_the_download_without_cookies(self):
        self.refresh()
        self.assertEqual(self.shown, [['online']])
        self.assertEqual((self.directory / 'online.png').read_bytes(), self.png)
        self.refresh()
        self.assertEqual(self.shown, [['online']], 'an unchanged catalogue leaves the cards alone')
        self.assertEqual([path for path, _, _ in self.requests],
                         ['/catalog/apps.json', '/catalog/online.png', '/catalog/apps.json'])
        self.assertTrue(all(cookie is None and sign_in is None for _, cookie, sign_in in self.requests))

    def test_offline_shows_the_bundled_list_first_and_the_last_download_after_that(self):
        type(self).files = {}
        self.refresh()
        self.assertEqual(self.shown, [['bundled']])
        self.assertFalse(self.directory.exists())
        type(self).files = {'/catalog/apps.json': manifest(entry('online')), '/catalog/online.png': self.png}
        self.refresh()
        self.assertEqual(self.shown[-1], ['online'])
        type(self).files = {}
        self.shown.clear()
        self.refresh(self.new_feed())
        self.assertEqual(self.shown, [['online']])

    def test_bad_manifest_or_missing_icon_keeps_the_last_good_copy(self):
        self.refresh()
        saved = (self.directory / 'apps.json').read_bytes()
        for files in ({'/catalog/apps.json': b'{"apps": [{}]}'},
                      {'/catalog/apps.json': manifest(entry('newer'))},
                      {'/catalog/apps.json': manifest(entry('newer')), '/catalog/newer.png': b'<html>'},
                      {'/catalog/apps.json': b'x' * (promo_feed.MANIFEST_LIMIT + 1)}):
            type(self).files = files
            self.refresh()
            self.assertEqual(self.shown, [['online']])
            self.assertEqual((self.directory / 'apps.json').read_bytes(), saved)

    def test_slow_first_visit_shows_the_bundled_list_and_then_the_newer_one(self):
        self.feed.open()
        self.feed.fallback.timeout.emit()
        self.assertEqual(self.shown, [['bundled']])
        self.refresh()
        self.assertEqual(self.shown, [['bundled'], ['online']])


@unittest.skipUnless(HAS_QT, 'Native page checks require Qt')
class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_only_the_light_theme_has_an_edge_and_it_is_as_faint_as_on_windows(self):
        from PySide6.QtGui import QColor, QPalette
        from little_launcher.launcher_card import SurfaceColors
        for window, text, edged in (('#202326', '#fcfcfc', False), ('#eff0f1', '#232629', True)):
            palette = QPalette(QColor(window), QColor(window))
            palette.setColor(QPalette.WindowText, QColor(text))
            colors = SurfaceColors(palette)
            self.assertEqual(colors.edge is not None, edged)
            self.assertGreater(colors.card.lightnessF(), QColor(window).lightnessF())
            if edged:
                self.assertAlmostEqual(colors.edge.alphaF(), .06, delta=.005)

    def test_cards_open_their_link_in_the_browser_and_stack_when_narrow(self):
        from unittest.mock import patch
        from PySide6.QtCore import QObject, Signal

        class Feed(QObject):
            changed = Signal(object, object)
            opened = 0

            def open(self):
                Feed.opened += 1

        language('en-US')
        self.addCleanup(i18n.configure, lambda: None, lambda: [])
        feed = Feed()
        page = OtherAppsPage(Path('/nonexistent'), feed=feed)
        page.resize(900, 600)
        page.show()
        self.assertEqual(Feed.opened, 1)
        copy_ = CatalogCopy(bundled_directory())
        long_text = 'Plug in a hub and the whole desk follows, whatever it was doing before. ' * 3
        feed.changed.emit(parse_catalog(manifest(entry(name='<b>One</b>', blurb=long_text), entry('two'))), copy_)
        self.app.processEvents()

        buttons = page.findChildren(QPushButton)
        self.assertEqual([button.accessibleName() for button in buttons], ['View in Store: <b>One</b>', 'View in Store: Two'])
        with patch('little_launcher.other_apps_page.QDesktopServices.openUrl') as opened:
            buttons[0].click()
        self.assertEqual(opened.call_args.args[0].toString(), STORE_LINK)

        row = buttons[0].parentWidget()
        self.assertGreater(buttons[0].x(), row.text.geometry().right())
        for width in (320, 420, 900):
            page.resize(width, 600)
            self.app.processEvents()
            self.assertLessEqual(page.scroll.widget().width(), page.scroll.viewport().width())
            self.assertGreaterEqual(row.text.height(), row.text.heightForWidth(row.text.width()))
            self.assertLessEqual(row.text.geometry().bottom(), row.height())
            stacked = buttons[0].y() > row.text.geometry().bottom()
            self.assertTrue(stacked or row.text.width() >= MINIMUM_TEXT_WIDTH, width)
        page.hide()


if __name__ == '__main__':
    unittest.main()
