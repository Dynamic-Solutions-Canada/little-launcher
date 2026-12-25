"""The icons web pages declare, kept on this device so a web launcher shows its site's icon in the tray.

They are never written into the launcher document, so they are not synced or exported: each device takes its own from
the page. A launcher uses one only while the user has not chosen an icon (see ``LauncherIcons.resolve``).
"""
import hashlib
import time
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtGui import QIcon, QImage, QPixmap

from .document import DocumentError, JsonObject, normalize_web_address, web_address
from .site_icon import decoded_image, normalized_png
from .storage import atomic_write

_WIDTH = 'SourceWidth'  # PNG text: the width the site sent, before scaling to 64 pixels.
_MAX_AGE = 7 * 24 * 60 * 60  # Seconds before an icon of the same size may replace the stored one.


def same_site(home, page) -> bool:
    """Whether a page belongs to the launcher's address: the same host, with or without ``www.``, never less secure.

    ``sameSite`` in browser/urls.cjs applies the same rule before the icon is sent.
    """
    try:
        first, second = urlsplit(home), urlsplit(page)
        if not first.hostname or not second.hostname or (first.scheme == 'https' and second.scheme != 'https'):
            return False
        return (first.hostname.removeprefix('www.') == second.hostname.removeprefix('www.')
                and (first.port, first.scheme) in ((second.port, second.scheme), (None, 'http')))
    except ValueError:
        return False


class PageIcons:
    """Stored site icons, one file per launcher and address, so a changed address never keeps the old site's icon."""

    def __init__(self, directory):
        self.directory = Path(directory) / 'page-icons'

    def _path(self, launcher: JsonObject):
        try:
            address = urlsplit(normalize_web_address(web_address(launcher)))
        except DocumentError:
            return None
        identity = f"{launcher.get('Id', '')}\n{address.scheme}://{address.netloc}"
        return self.directory / (hashlib.sha256(identity.encode()).hexdigest() + '.png')

    def icon(self, launcher: JsonObject):
        """The stored icon as a QIcon, or None when there is none that can be read."""
        path = self._path(launcher)
        pixmap = QPixmap()
        # Read here, not by Qt: it caches pictures by path and can return the one this file held before.
        try:
            found = path is not None and pixmap.loadFromData(path.read_bytes())
        except OSError:
            return None
        return QIcon(pixmap) if found else None

    def adopt(self, launcher: JsonObject, raw: bytes) -> bool:
        """Store the bytes a page declared, and return whether the launcher's icon changed.

        A smaller icon never replaces a larger one, and one of the same size only after a week: some sites change
        their icon with the number of unread messages, and a tray icon should not follow that.
        """
        path, image = self._path(launcher), decoded_image(raw)
        if path is None or image is None:
            return False

        stored = QImage(str(path)) if path.is_file() else QImage()
        if not stored.isNull():
            width = int(stored.text(_WIDTH) or 0)
            recent = time.time() - path.stat().st_mtime < _MAX_AGE
            if image.width() < width or (image.width() == width and recent):
                return False

        try:
            atomic_write(path, normalized_png(raw, {_WIDTH: str(image.width())}))
        except OSError:
            return False  # The launcher keeps the icon it has; the next visit tries again.
        return True

    def prune(self, launchers):
        """Delete the icons of launchers that were removed or point to another site."""
        if not self.directory.is_dir():
            return
        wanted = {self._path(launcher) for launcher in launchers if launcher.get('Kind') == 1}
        for path in self.directory.glob('*.png'):
            if path in wanted:
                continue
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass  # Unused, so harmless; the tray must still be updated.
