"""Ubuntu's permission for the web launchers' browser sandbox.

Since 24.04, Ubuntu lets only programs named in an AppArmor rule use user namespaces, which Chromium's sandbox needs.
An AppImage has no such rule, so its browser cannot start. With the user's consent, and an administrator's password,
this adds one for this AppImage. The sandbox itself is never turned off.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

from PySide6.QtCore import QObject, QProcess, Signal

from . import i18n

RESTRICTION = Path('/proc/sys/kernel/apparmor_restrict_unprivileged_userns')
RULES = Path('/etc/apparmor.d')

# Creates a user namespace and uses a capability inside it, as the sandbox does. Ubuntu lets it create one, but refuses
# everything it is for, so any failure counts.
PROBE = ('import ctypes,os,sys\n'
         'libc=ctypes.CDLL(None,use_errno=True)\n'
         'uid=os.getuid()\n'
         'sys.exit(1) if libc.unshare(0x10000000) else None\n'
         'open("/proc/self/uid_map","w").write(f"0 {uid} 1")\n'
         'sys.exit(1 if libc.unshare(0x20000000) else 0)\n')

# Run as root. $1 is the rule's name and $2 its text. A rule that does not load is not left behind.
ADD = ('umask 022; printf "%s" "$2" > "/etc/apparmor.d/$1"; '
       'apparmor_parser -r "/etc/apparmor.d/$1" || { rm -f "/etc/apparmor.d/$1"; exit 1; }')
REMOVE = 'apparmor_parser -R "/etc/apparmor.d/$1" || true; rm -f "/etc/apparmor.d/$1"'


def shell_input(script, *arguments):
    """The text that makes a shell run ``script`` with ``arguments`` when it reads its commands from its input.

    The braces make the shell read everything before it starts, so input that was cut off runs nothing.
    """
    values = ' '.join(shlex.quote(argument) for argument in arguments)
    return f'{{\nset -- {values}\n{script}\nexit\n}}\n'


def quoted_path(path):
    """Write a path as a literal in an AppArmor rule, where some characters are patterns."""
    value = str(path)
    if any(ord(character) < 32 for character in value):
        raise ValueError('The path contains control characters.')
    return ''.join('\\' + character if character in '\\"*?[]{}^' else character for character in value)


def others(prefixes):
    """AppArmor patterns that together match every path not starting with one of ``prefixes``.

    Two rules that say different things about one path are an error, and Ubuntu 24.04 has no rule priorities, so
    "everything else" has to be spelled out: for each step into a prefix, that path itself (``/usr/bin/fuser`` on the
    way to ``fusermount``), and any character that leaves them all.
    """
    patterns = []
    for stem in sorted({prefix[:length] for prefix in prefixes for length in range(1, len(prefix))}):
        following = ''.join(sorted({prefix[len(stem)] for prefix in prefixes
                                    if prefix.startswith(stem) and len(prefix) > len(stem)}))
        if not stem.endswith('/'):
            patterns.append(quoted_path(stem))
        patterns.append(f'{quoted_path(stem)}[^{following}]**')
    return patterns


def rule_text(name, image, mounts):
    """The rule for ``image``, an AppImage that mounts itself in the folder ``mounts``.

    The app may do whatever it could before, and use user namespaces. Its own parts keep that permission: the
    mounted files, the desktop's Python that starts it on KDE, and the tool that mounts it, which Ubuntu's own rule
    would otherwise stop. Everything else it starts, such as a shortcut's program, runs without it.
    """
    own = [str(mounts).rstrip('/') + '/.mount_', '/usr/bin/python3', '/usr/bin/fusermount']
    lines = ['# Added by Little Launcher, so that its web launchers can use the browser sandbox.',
             '# Remove it on the Settings page of Little Launcher.', 'abi <abi/4.0>,', '',
             f'profile {name} "{quoted_path(image)}" flags=(attach_disconnected,mediate_deleted) {{']
    lines += [f'  allow {right},' for right in (
        'userns', 'capability', 'file rwlkm /{**,}', 'network', 'unix', 'ptrace', 'signal', 'mqueue', 'io_uring',
        'mount', 'umount', 'pivot_root', 'dbus')]
    lines += [f'  allow "{quoted_path(prefix)}**" ix,' for prefix in own]
    lines += [f'  allow "{pattern}" pux,' for pattern in others(own)]
    return '\n'.join(lines) + '\n}\n'


class SandboxPermission(QObject):
    """Whether Ubuntu blocks the browser, and the rule that allows it."""

    # Whether it worked, and whether the user simply closed the password window.
    finished = Signal(bool, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.name = f'little-launcher-{os.getuid()}'
        self.process = None
        self.started = time.time()

    @staticmethod
    def image():
        """The AppImage as the kernel sees it, or None when running from source or in a preview."""
        value = os.environ.get('APPIMAGE')
        if not value or os.environ.get('LITTLE_LAUNCHER_PREVIEW_ID'):
            return None
        path = Path(value).resolve()
        return path if path.is_file() else None

    def restricted(self):
        """Whether this system asks for a rule at all, and this copy of the app can have one."""
        try:
            return RESTRICTION.read_text().strip() == '1' and self.image() is not None
        except OSError:
            return False

    def blocked(self):
        """Whether the browser's sandbox would fail now. Tried out, because other rules may allow it as well."""
        if not self.restricted():
            return False
        try:
            return subprocess.run([sys.executable, '-I', '-c', PROBE], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=5).returncode != 0
        except (OSError, subprocess.SubprocessError):
            return False  # Unknown: let the browser try.

    def text(self):
        mounts = Path(os.environ.get('APPDIR') or '/tmp/.mount').parent
        return rule_text(self.name, self.image(), mounts)

    def awaits_restart(self):
        """Whether the rule for this very file was added while the app ran, and so counts from its next start.

        One that was there before and still does not help has to be added again, not waited for.
        """
        try:
            rule = RULES / self.name
            return rule.stat().st_mtime > self.started and rule.read_text() == self.text()
        except (OSError, ValueError):
            return False

    def present(self):
        """Whether any rule of ours is there, also one for a file that has since moved."""
        return (RULES / self.name).exists()

    def allow(self):
        self._as_administrator('linuxSandbox.title', ADD, self.name, self.text())

    def remove(self):
        self._as_administrator('linuxSandbox.removeRule', REMOVE, self.name)

    def _as_administrator(self, purpose, script, *arguments):
        """Run a fixed script after the desktop asked for a password. ``finished`` tells how it went.

        The password window shows the command it is for, in a sentence no app can change, and cuts the middle out of
        one over 80 bytes. So the script goes in as input, and the command only says what it is for: ``purpose``
        names that text. The shell ignores it, and the script replaces it with its own arguments.
        """
        if self.process:
            return
        pkexec = shutil.which('pkexec')
        if not pkexec:
            self.finished.emit(False, False)
            return
        self.process = QProcess(self)
        self.process.finished.connect(self._done)
        self.process.errorOccurred.connect(self._failed)
        self.process.start(pkexec, ['/bin/sh', '-s', f'Little Launcher: {i18n.t(purpose)}'])
        self.process.write(shell_input(script, *arguments).encode())
        self.process.closeWriteChannel()

    def _done(self, code, _status):
        self.process.deleteLater()
        self.process = None
        self.finished.emit(code == 0, code == 126)  # 126: pkexec's password window was closed.

    def _failed(self, error):
        if error == QProcess.FailedToStart:
            self._done(1, None)
