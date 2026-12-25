"""Theme colours, the drawn style and keyboard order, where Qt's own behaviour is not enough (UI-16)."""
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch

try:
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QColor, QIcon, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget
    from little_launcher.app_colors import AppColors, is_dark, neutral_palette
    from little_launcher.app_style import AppStyle, style_sheet
    from little_launcher.forms import BookmarkDialog, ShortcutDialog
    from little_launcher.launcher_card import SurfaceColors, readable_on
    from little_launcher.launcher_settings import LauncherDialog
    from little_launcher.symbols import SYMBOLS, show_symbol, symbol_icon
    from little_launcher.toggle_switch import ToggleSwitch
    HAS_QT = True
except ImportError:
    HAS_QT = False


class Desktop:
    """An application whose desktop reports one theme and supplies another's colours."""

    def __init__(self, scheme, palette):
        self.scheme, self.supplied, self.current = scheme, palette, palette
        self.hints = Mock(colorScheme=lambda: self.scheme)

    def styleHints(self):
        return self.hints

    def palette(self):
        return self.current

    def setPalette(self, palette):
        """A default palette brings the desktop's own colours back, as in Qt."""
        self.current = self.supplied if palette.resolveMask() == 0 else palette


@unittest.skipUnless(HAS_QT, 'Native theme checks require Qt')
class ColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.accent = QColor('#aa3377')
        self.light, self.dark = (neutral_palette(dark, self.accent) for dark in (False, True))

    def test_late_dark_report_recolours_the_app_and_keeps_the_accent(self):
        desktop = Desktop(Qt.ColorScheme.Light, self.light)
        with patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'ubuntu:GNOME'}), \
                patch('little_launcher.app_colors.desktop_scheme', return_value=None):
            colors = AppColors(desktop)
            colors.set_theme(0)
            self.assertFalse(is_dark(desktop.current))
            desktop.scheme = Qt.ColorScheme.Dark
            colors.apply()
            self.assertTrue(is_dark(desktop.current))
            self.assertEqual(desktop.current.color(QPalette.Highlight), self.accent)
            desktop.scheme = Qt.ColorScheme.Light
            colors.apply()
            self.assertIs(desktop.current, self.light)

    def test_dark_gnome_is_followed_from_the_start_although_qt_says_light(self):
        desktop = Desktop(Qt.ColorScheme.Light, self.light)
        with patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'ubuntu:GNOME'}), \
                patch('little_launcher.app_colors.desktop_scheme', return_value=Qt.ColorScheme.Dark):
            colors = AppColors(desktop)
            colors.set_theme(0)
            self.assertTrue(is_dark(desktop.current))
            colors.set_theme(1)
            self.assertFalse(is_dark(desktop.current))

    def test_kde_keeps_its_colours_when_followed_but_not_against_a_choice(self):
        desktop = Desktop(Qt.ColorScheme.Light, self.dark)
        with patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'KDE'}):
            colors = AppColors(desktop)
            colors.set_theme(0)
            self.assertIs(desktop.current, self.dark)
            colors.set_theme(1)
            self.assertFalse(is_dark(desktop.current))
            colors.set_theme(2)
            self.assertIs(desktop.current, self.dark)
            colors.set_theme(0)
            self.assertIs(desktop.current, self.dark)


    def test_new_kde_account_without_saved_colours_is_neutral_instead_of_beige(self):
        beige = QPalette(QColor('#dfdcd9'), QColor('#d6d2d0'))
        with patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'KDE'}):
            for scheme, dark in ((Qt.ColorScheme.Light, False), (Qt.ColorScheme.Dark, True)):
                desktop = Desktop(scheme, beige)
                AppColors(desktop).set_theme(0)
                self.assertNotEqual(desktop.current.color(QPalette.Window), QColor('#d6d2d0'))
                self.assertEqual(is_dark(desktop.current), dark)


@unittest.skipUnless(HAS_QT, 'Native style checks require Qt')
class StyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_sheet_is_complete_in_both_themes_and_only_reapplied_when_it_changes(self):
        accent = QColor('#aa3377')
        light, dark = (style_sheet(SurfaceColors(neutral_palette(is_dark, accent))) for is_dark in (False, True))
        self.assertNotEqual(light, dark)
        for sheet in (light, dark):
            self.assertIn(accent.name(), sheet)
            for picture in re.findall(r'url\("([^"]+)"\)', sheet):
                self.assertTrue(Path(picture).is_file(), picture)

        application = Mock(palette=lambda: neutral_palette(True, accent), styleSheet=lambda: dark)
        AppStyle.refresh(Mock(application=application))
        application.setStyleSheet.assert_not_called()

    def test_text_field_lines_and_text_stand_out_in_both_themes(self):
        def contrast(one, other):
            def luminance(color):
                parts = [part / 12.92 if part <= .04045 else ((part + .055) / 1.055) ** 2.4 for part in color.getRgbF()[:3]]
                return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]
            low, high = sorted((luminance(one), luminance(other)))
            return (high + .05) / (low + .05)

        for is_dark in (False, True):
            colors = SurfaceColors(neutral_palette(is_dark, QColor('#3daee9')))
            for surface in (colors.window, colors.card, colors.field):
                self.assertGreater(contrast(colors.secondary, surface), 3)
                self.assertGreater(contrast(colors.text, surface), 7)

    def test_text_on_the_accent_is_black_or_white_whichever_reads_better(self):
        for accent, expected in (('#3daee9', 'black'), ('#4cc2ff', 'black'), ('#005fb8', 'white'), ('#aa3377', 'white')):
            self.assertEqual(readable_on(QColor(accent)), QColor(expected), accent)

    def test_a_short_dropdown_list_shows_every_entry_without_scrolling(self):
        from little_launcher.elided_combo import ElidedComboBox
        window = QWidget()
        window.setStyleSheet(style_sheet(SurfaceColors(QApplication.palette())))
        combo = ElidedComboBox(window)
        window.show()
        for count in (1, 2, 3):
            combo.addItem(f'Entry {count}')
            combo.showPopup()
            QApplication.processEvents()
            self.assertEqual(combo.view().verticalScrollBar().maximum(), 0, count)
            self.assertGreaterEqual(combo.view().viewport().height(), combo.view().sizeHintForRow(0) * count)
            combo.hidePopup()
        window.hide()

    def test_every_symbol_is_drawn_in_the_text_colour_and_follows_it(self):
        def ink(icon, mode=QIcon.Normal):
            image = icon.pixmap(QSize(24, 24), 1, mode).toImage()
            colors = [image.pixelColor(x, y) for x in range(24) for y in range(24)]
            return max(colors, key=lambda color: color.alpha())

        button = QPushButton('Add')
        self.addCleanup(button.deleteLater)
        original = self.app.palette()
        self.addCleanup(self.app.setPalette, original)
        for is_dark in (True, False):
            palette = neutral_palette(is_dark, QColor('#3daee9'))
            self.app.setPalette(palette)
            for drawing in SYMBOLS.glob('*.svg'):
                color = ink(symbol_icon(drawing.stem))
                self.assertGreater(color.alpha(), 150, drawing.stem)
                self.assertAlmostEqual(color.lightnessF(), palette.windowText().color().lightnessF(), delta=.05)
            self.assertNotEqual(ink(symbol_icon('add')), ink(symbol_icon('add'), QIcon.Disabled))
        show_symbol(button, 'add')
        self.assertGreater(button.iconSize().width(), button.iconSize().height())  # Room before the text.

    def test_switch_toggles_from_its_whole_area_and_keeps_check_box_behaviour(self):
        switch = ToggleSwitch('Open as app window')
        switch.resize(switch.sizeHint())
        self.assertTrue(switch.hitButton(switch.rect().center()))
        self.assertTrue(switch.hitButton(switch.rect().topLeft()))
        switch.click()
        self.assertTrue(switch.isChecked())
        self.assertGreater(switch.sizeHint().width(), ToggleSwitch().sizeHint().width())


@unittest.skipUnless(HAS_QT, 'Native dialog checks require Qt')
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_forms_start_in_a_field_and_reach_the_buttons_last(self):
        launcher = {'Id': 'a', 'Name': 'A', 'Kind': 0, 'Items': []}
        for dialog, first, buttons in ((bookmark := BookmarkDialog('', ''), bookmark.name, bookmark.buttons.buttons()),
                                       (item := ShortcutDialog(), None, item.buttons.buttons()),
                                       (settings := LauncherDialog(launcher), settings.name, [settings.done_button])):
            with self.subTest(type(dialog).__name__):
                dialog.show()
                self.app.processEvents()
                if first is not None:
                    self.assertIs(dialog.focusWidget(), first)
                self.assertNotIsInstance(dialog.focusWidget(), (QPushButton, type(None)))
                order, widget = [], dialog.nextInFocusChain()
                while widget is not dialog:
                    if widget.focusPolicy() & Qt.TabFocus and widget.isVisibleTo(dialog):
                        order.append(widget)
                    widget = widget.nextInFocusChain()
                self.assertEqual(set(order[-len(buttons):]), set(buttons))
                self.assertEqual([button.isDefault() for button in order[-len(buttons):]].count(True), 1)
                self.assertGreater(len(order), len(buttons))
                dialog.hide()

    def test_enter_presses_the_default_in_a_field_and_the_focused_button_otherwise(self):
        from PySide6.QtTest import QTest
        for on_cancel, result in ((False, BookmarkDialog.Accepted), (True, BookmarkDialog.Rejected)):
            dialog = BookmarkDialog('Example', 'https://example.com')
            results = []
            dialog.finished.connect(results.append)
            dialog.show()
            self.app.processEvents()
            target = dialog.name
            if on_cancel:
                target = next(button for button in dialog.buttons.buttons() if button is not dialog.save_button)
                target.setFocus()
            QTest.keyClick(target, Qt.Key_Return)
            self.assertEqual(results, [result])

    def test_icon_chooser_confirms_with_enter_rather_than_browsing_for_a_file(self):
        from little_launcher.icon_picker import IconPicker
        dialog = IconPicker({'Id': 'a', 'Name': 'A', 'Kind': 0, 'Items': []})
        with patch.object(dialog, 'reveal_selection') as reveal:
            dialog.show()
            self.app.processEvents()
        reveal.assert_called_once()
        self.assertTrue(dialog.confirm.isDefault())
        self.assertFalse(dialog.browse_button.isDefault())
        dialog.hide()

    def test_sections_keep_their_height_when_the_window_has_room_to_spare(self):
        from little_launcher.launcher_settings import LauncherDialog
        dialog = LauncherDialog({'Id': 'a', 'Name': 'A', 'Kind': 0, 'Items': []})
        dialog.show()
        frame = dialog.section_widgets['General'][0]
        dialog.resize(560, dialog.height())
        self.app.processEvents()
        natural = frame.height()
        dialog.section_widgets['Appearance'][1].setChecked(False)
        dialog.resize(560, 900)
        self.app.processEvents()
        self.assertEqual(frame.height(), natural)
        dialog.hide()

    def test_removal_questions_default_to_no(self):
        from little_launcher.item_editing import ItemEditingSession
        session = Mock(original={'Items': [{}]}, parent_widget=None)
        with patch('little_launcher.item_editing.QMessageBox.question', return_value=QMessageBox.No) as ask:
            ItemEditingSession.remove_item(session, (0,))
        self.assertEqual(ask.call_args.args[-1], QMessageBox.No)
        session.commit.assert_not_called()


@unittest.skipUnless(HAS_QT, 'The desktop integration requires Qt')
class TrayPositioningTests(unittest.TestCase):
    """The KWin script is loaded for as long as the app runs, and leaves nothing in the desktop's settings."""

    def setUp(self):
        from little_launcher.desktop import DesktopIntegration
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.loaded = set()
        self.refuses = False
        environment = patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'KDE', 'XDG_DATA_HOME': folder.name})
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop('LITTLE_LAUNCHER_PREVIEW_ID', None)
        call = patch.object(DesktopIntegration, '_call', self._kwin)
        call.start()
        self.addCleanup(call.stop)
        self.integration = DesktopIntegration()
        self.script = self.data / 'io.github.RyanEwen.LittleLauncher/kwin-flyouts.js'

    def _kwin(self, *arguments):
        """KWin's scripting service, called on the class, so without an instance."""
        method, rest = arguments[2].rsplit('.', 1)[-1], arguments[3:]
        if method == 'isScriptLoaded':
            return str(rest[0] in self.loaded).lower()
        if method == 'loadScript' and not self.refuses:
            self.assertTrue(Path(rest[0]).is_file())
            self.loaded.add(rest[1])
        if method == 'unloadScript':
            self.loaded.discard(rest[0])
        return ''

    def test_it_is_loaded_while_wanted_and_gone_when_the_app_ends(self):
        self.integration.set_wanted(True)
        self.assertTrue(self.integration.supports_launcher('any'))
        self.integration.close()
        self.assertEqual((self.loaded, self.script.exists()), (set(), False))

    def test_it_comes_back_after_kwin_restarts(self):
        self.integration.set_wanted(True)
        self.loaded.clear()
        self.integration.refresh()
        self.assertTrue(self.integration.enabled)

    def test_turned_off_it_stays_off_and_releases_open_windows(self):
        self.integration.set_wanted(True)
        self.integration.set_wanted(False)
        self.integration.refresh()
        self.assertEqual((self.loaded, self.integration.enabled), ({'little-launcher-release'}, False))
        self.integration.close()
        self.assertEqual((self.loaded, list(self.script.parent.iterdir())), (set(), []))

    def test_off_from_the_start_nothing_is_loaded(self):
        self.integration.set_wanted(False)
        self.integration.close()
        self.assertEqual(self.loaded, set())

    def test_the_script_an_earlier_version_installed_is_removed(self):
        installed = self.data / 'kwin/scripts/little-launcher'
        (installed / 'contents/code').mkdir(parents=True)
        (installed / 'contents/code/main.js').write_text('old')
        (installed / 'metadata.json').write_text('{}')
        self.loaded.add('little-launcher')
        with patch('little_launcher.desktop.shutil.which', return_value='/usr/bin/kwriteconfig6'), \
                patch('little_launcher.desktop.subprocess.run') as run:
            self.integration.set_wanted(True)
        self.assertIn('--delete', run.call_args.args[0])
        self.assertFalse(installed.exists())
        self.assertTrue(self.integration.enabled)

    def test_other_desktops_and_previews_never_load_it(self):
        for change in ({'XDG_CURRENT_DESKTOP': 'GNOME'}, {'LITTLE_LAUNCHER_PREVIEW_ID': 'x'}):
            with patch.dict(os.environ, change):
                self.integration.set_wanted(True)
                self.integration.refresh()
                self.assertEqual(self.loaded, set())

    def test_the_switch_is_on_by_default_and_keeps_only_a_choice_that_worked(self):
        from little_launcher.controller import LauncherController
        from little_launcher.settings import SettingsWindow
        controller = LauncherController(self.data / 'app')
        self.integration.set_wanted(True)
        window = SettingsWindow(controller, self.integration)
        self.addCleanup(window.close)
        window.refresh()
        self.assertTrue(window.placement_control.isChecked())
        window.placement_control.setChecked(False)
        self.assertFalse(controller.preferences.data['TrayPositioning'])
        self.assertNotIn('little-launcher', self.loaded)
        self.refuses = True
        with patch('little_launcher.settings.QMessageBox.warning') as warning:
            window.placement_control.setChecked(True)
        warning.assert_called_once()
        self.assertFalse(window.placement_control.isChecked())
        self.assertFalse(controller.preferences.data['TrayPositioning'])


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(HAS_QT, 'The tray menu needs Qt')
class TrayMenuTests(unittest.TestCase):
    def labels(self, desktop, identifier='a'):
        from little_launcher.tray import LauncherMenu
        with patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': desktop}):
            menu = LauncherMenu(identifier, None)
        return [LauncherMenu.ACTIONS[key][1] for key in menu.order if key in LauncherMenu.ACTIONS]

    def test_the_menu_can_open_the_launcher_where_a_click_does_not(self):
        rest = ['launcher-settings', 'settings', 'quit']
        self.assertEqual(self.labels('ubuntu:GNOME'), ['open'] + rest)
        self.assertEqual(self.labels('KDE'), rest)
        self.assertEqual(self.labels('ubuntu:GNOME', 'settings'), ['settings', 'quit'])


@unittest.skipUnless(HAS_QT, 'A launcher window needs Qt')
class LauncherWindowTests(unittest.TestCase):
    def test_a_launcher_in_its_own_window_is_titled_with_its_name_only(self):
        from little_launcher.flyout import ShortcutFlyout
        window = ShortcutFlyout({'Id': 'a', 'Name': 'Tools', 'Kind': 0, 'Items': []})
        self.addCleanup(window.close)
        self.assertEqual(window.windowTitle(), 'Tools')
