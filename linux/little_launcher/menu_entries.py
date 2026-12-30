"""Whether something else, such as Gear Lever or AppImageLauncher, already put this AppImage in the user's menu.

The entries themselves are read because no signal is reliable: Gear Lever sets DESKTOPINTEGRATION only in its own
entry, so it is missing when the app starts at sign-in or restarts into an update. The same code is in linux_app_kit's
registration.py (app-standards KIT-12), which replaces this file once this app uses that kit.
"""
import os
from pathlib import Path
import shlex


def is_in_menu_already(own_names, applications, image):
    """True when an entry in the applications folder, other than this app's own, is shown and opens the AppImage."""
    for path in Path(applications).glob('*.desktop'):
        if path.name in own_names:
            continue
        keys = _read_entry(path)
        is_shown = 'true' not in (keys.get('NoDisplay', '').lower(), keys.get('Hidden', '').lower())
        if is_shown and _is_same_file(_program(keys.get('Exec', '')), image):
            return True
    return False


def _read_entry(path):
    """The keys of a desktop entry's main group, or none when it can't be read."""
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, ValueError):
        return {}
    keys = {}
    group = ''
    for line in lines:
        if line.startswith('['):
            group = line.strip()
        elif group == '[Desktop Entry]' and '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            keys[key.strip()] = value.strip()
    return keys


def _program(command):
    """The program an Exec line starts, past an env in front of it, or nothing when the line makes no sense."""
    try:
        # As in desktop_argument, the file format's own backslashes come off before the argument's.
        words = shlex.split(command.replace('\\\\', '\\'))
    except ValueError:
        return ''
    if words and os.path.basename(words[0]) == 'env':
        words = [word for word in words[1:] if '=' not in word.split('/', 1)[0]]
    return words[0].replace('%%', '%') if words else ''


def _is_same_file(path, image):
    try:
        return path.startswith('/') and os.path.samefile(path, image)
    except OSError:
        return False
