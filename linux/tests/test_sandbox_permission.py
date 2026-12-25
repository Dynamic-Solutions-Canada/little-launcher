"""Ubuntu's permission for the browser sandbox. Nothing here changes the system: pkexec and the probe are replaced."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

try:
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
    from little_launcher import sandbox_permission
    from little_launcher.sandbox_permission import SandboxPermission, others, quoted_path, rule_text, shell_input
    from little_launcher import i18n
    from little_launcher.sandbox_prompt import SandboxPrompt
    HAS_QT = True
except ImportError:
    HAS_QT = False


def matches(pattern, path):
    """AppArmor's own reading of the few pattern forms the rule uses."""
    return re.fullmatch(re.escape(pattern).replace(r'\[\^', '[^').replace(r'\]', ']').replace(r'\*\*', '.*'), path)


@unittest.skipUnless(HAS_QT, 'The permission needs Qt')
class RuleTests(unittest.TestCase):
    def test_every_path_has_exactly_one_meaning(self):
        own = ['/tmp/.mount_', '/usr/bin/python3', '/usr/bin/fusermount']
        patterns = others(own)
        for path in ('/usr/bin/firefox', '/usr/bin/pytest', '/usr/bin/perl', '/usr/bin/fuser', '/usr/bin/python', '/opt/a/b', '/home/me/run.sh',
                     '/tmp/evil', '/tmp/.mine', '/usr/lib/x', '/usr/binary', '/snap/bin/code', '/tmpfiles', '/t', '/x'):
            self.assertTrue(any(matches(pattern, path) for pattern in patterns), path)
        for path in ('/tmp/.mount_LittleAbc/usr/bin/python3.11', '/usr/bin/python3.14', '/usr/bin/fusermount3'):
            self.assertFalse([pattern for pattern in patterns if matches(pattern, path)], path)

    def test_a_path_is_taken_literally(self):
        self.assertEqual(quoted_path('/a "b" [x]{y}*'), '/a \\"b\\" \\[x\\]\\{y\\}\\*')
        with self.assertRaises(ValueError):
            quoted_path('/a\n}')

    def test_the_rule_is_for_one_file(self):
        text = rule_text('little-launcher-1', '/home/a/L.AppImage', '/tmp')
        self.assertIn('profile little-launcher-1 "/home/a/L.AppImage"', text)
        self.assertIn('allow "/tmp/.mount_**" ix,', text)


@unittest.skipUnless(HAS_QT, 'The permission needs Qt')
class PasswordWindowTests(unittest.TestCase):
    """What pkexec is given: its password window shows the command, and the script goes in as input."""

    def run_shell(self, text):
        return subprocess.run(['/bin/sh', '-s', 'Little Launcher: a purpose'], input=text, capture_output=True, text=True, timeout=5)

    def test_the_script_gets_its_own_arguments_unchanged(self):
        value = 'a "b" $HOME `id` \\ \'c\'\n}\nlast'
        done = self.run_shell(shell_input('printf "%s|%s" "$1" "$2"', 'name', value))
        self.assertEqual((done.returncode, done.stdout), (0, f'name|{value}'))

    def test_a_failure_is_reported(self):
        self.assertEqual(self.run_shell(shell_input('false || { true; exit 1; }', 'x')).returncode, 1)
        self.assertEqual(self.run_shell(shell_input('false', 'x')).returncode, 1)

    def test_input_that_was_cut_off_runs_nothing(self):
        text = shell_input('echo ran', 'x')
        self.assertEqual(self.run_shell(text[:-3]).stdout, '')

    def test_the_command_is_short_enough_to_be_shown_whole_in_every_language(self):
        for purpose in ('linuxSandbox.title', 'linuxSandbox.removeRule'):
            for identity in ('en-US', 'es-ES', 'fr-FR', 'de-DE', 'zh-CN', 'pt-BR', 'ja-JP'):
                command = '/bin/sh -s Little Launcher: ' + i18n.read_catalog(identity)[purpose]
                self.assertLessEqual(len(command.encode()), 80, (identity, purpose))


@unittest.skipUnless(HAS_QT, 'The permission needs Qt')
class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'rules').mkdir()
        self.restriction = self.root / 'restriction'
        self.restriction.write_text('1\n')
        image = self.root / 'L.AppImage'
        image.write_text('')
        for change in (patch.object(sandbox_permission, 'RESTRICTION', self.restriction),
                       patch.object(sandbox_permission, 'RULES', self.root / 'rules'),
                       patch.dict(os.environ, {'APPIMAGE': str(image), 'APPDIR': '/tmp/.mount_x'})):
            change.start()
            self.addCleanup(change.stop)
        os.environ.pop('LITTLE_LAUNCHER_PREVIEW_ID', None)
        self.permission = SandboxPermission()
        self.permission.started -= 60  # File times are coarser than the clock.

    def probe(self, code):
        return patch.object(sandbox_permission.subprocess, 'run', return_value=SimpleNamespace(returncode=code))

    def test_only_a_system_with_the_restriction_is_tested(self):
        with self.probe(1) as run:
            self.assertTrue(self.permission.blocked())
            self.restriction.write_text('0\n')
            self.assertFalse(self.permission.blocked())
            self.restriction.unlink()
            self.assertFalse(self.permission.blocked())
            run.assert_called_once()

    def test_source_and_preview_runs_never_ask(self):
        with self.probe(1), patch.dict(os.environ, {'LITTLE_LAUNCHER_PREVIEW_ID': 'x'}):
            self.assertFalse(self.permission.blocked())
        with self.probe(1), patch.dict(os.environ):
            del os.environ['APPIMAGE']
            self.assertFalse(self.permission.blocked())

    def test_opening_a_page_asks_and_loading_ahead_does_not(self):
        from little_launcher.browser import BrowserHost
        host = BrowserHost(self.root)
        asked = Mock()
        host.permission_needed.connect(asked)
        host.permission = SimpleNamespace(blocked=lambda: True)
        with patch.dict(os.environ, {'LITTLE_LAUNCHER_ELECTRON': '/bin/true'}):
            host.send({'type': 'configure', 'launcher': {'Id': 'a', 'Name': 'A', 'Kind': 1, 'WebUrl': 'https://example.com'}})
            asked.assert_not_called()
            host.show({'Id': 'a', 'Name': 'A', 'Kind': 1, 'WebUrl': 'https://example.com'}, None)
        asked.assert_called_once()
        self.assertEqual(host.pending, [])

    def prompt(self, **state):
        window = QWidget()
        self.addCleanup(window.deleteLater)
        prompt = SandboxPrompt(window, self.permission)
        self.restarts = Mock()
        prompt.restart_requested.connect(self.restarts)
        for name, value in state.items():
            change = patch.object(self.permission, name, value)
            change.start()
            self.addCleanup(change.stop)
        return prompt

    def test_allowing_adds_the_rule_and_restarts(self):
        prompt = self.prompt(allow=Mock(side_effect=lambda: self.permission.finished.emit(True, False)))
        with patch.object(prompt, '_question', return_value=True):
            prompt.ask()
        self.restarts.assert_called_once()

    def test_a_closed_password_window_is_no_failure(self):
        prompt = self.prompt(allow=Mock(side_effect=lambda: self.permission.finished.emit(False, True)))
        with patch.object(prompt, '_question', return_value=True), patch.object(QMessageBox, 'warning') as warning:
            prompt.ask()
        warning.assert_not_called()
        self.restarts.assert_not_called()

    def test_a_rule_already_there_only_needs_a_restart(self):
        (self.root / 'rules' / self.permission.name).write_text(self.permission.text())
        prompt = self.prompt(allow=Mock())
        with patch.object(prompt, '_question', return_value=True) as question:
            prompt.ask()
        self.assertEqual(question.call_args.args[0], 'linuxSandbox.restartTitle')
        self.permission.allow.assert_not_called()
        self.restarts.assert_called_once()

    def test_a_rule_that_was_there_and_does_not_help_is_added_again(self):
        (self.root / 'rules' / self.permission.name).write_text(self.permission.text())
        self.permission.started += 120
        prompt = self.prompt(allow=Mock())
        with patch.object(prompt, '_question', return_value=True):
            prompt.ask()
        self.permission.allow.assert_called_once()

    def test_a_rule_for_a_moved_file_is_replaced_not_removed(self):
        (self.root / 'rules' / self.permission.name).write_text('for another path')
        prompt = self.prompt()
        with self.probe(1):
            self.assertFalse(prompt.can_remove())
        with self.probe(0):
            self.assertTrue(prompt.can_remove())

    def test_removing_asks_first_and_does_not_restart(self):
        (self.root / 'rules' / self.permission.name).write_text(self.permission.text())
        prompt = self.prompt(remove=Mock(side_effect=lambda: self.permission.finished.emit(True, False)))
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.No):
            prompt.toggle()
        self.permission.remove.assert_not_called()
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            prompt.toggle()
        self.permission.remove.assert_called_once()
        self.restarts.assert_not_called()


if __name__ == '__main__':
    unittest.main()
