"""Keeps the "Our other apps" catalogue current: shown from disk at once, refreshed from the web."""
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .promo_catalog import ICON_LIMIT, MANIFEST_LIMIT, MANIFEST_URL, CatalogCopy, CatalogError, bundled_directory, parse_catalog
from .public_request import public_request

# The Windows page's values: how long one request may take, and how long a first visit waits for
# the web before it settles for the bundled list.
REQUEST_TIMEOUT_MS = 10_000
FIRST_VISIT_WAIT_MS = 1_500


class PromotedAppsFeed(QObject):
    """Emits ``changed`` with (apps, CatalogCopy) whenever the list to show is different.

    A refresh that fails for any reason, being offline included, is silent and keeps the last good
    copy, so the page never shows an error.
    """
    changed = Signal(object, object)

    def __init__(self, directory: Path, parent=None, *, url=MANIFEST_URL, bundled: Path | None = None):
        """``directory`` holds the last good download. ``url`` and ``bundled`` are for tests."""
        super().__init__(parent)
        self.cache = CatalogCopy(directory)
        self.bundled = CatalogCopy(bundled or bundled_directory())
        self.url = url
        self.manager = QNetworkAccessManager(self)
        self.manager.authenticationRequired.connect(lambda reply, _: reply.abort())
        self.shown = None
        self.refreshing = False
        self.pending = {}
        self.fallback = QTimer(self)
        self.fallback.setSingleShot(True)
        self.fallback.timeout.connect(self._show_bundled)

    def open(self):
        """Show the best local copy, then look for a newer catalogue. Call when the page opens."""
        if self.shown is None:
            apps = self.cache.apps()
            if apps is not None:
                self._show(apps, self.cache)
            else:
                self.fallback.start(FIRST_VISIT_WAIT_MS)
        if not self.refreshing:
            self.refreshing = True
            self._download(self.url, MANIFEST_LIMIT, self._manifest_arrived)

    def _show(self, apps, copy):
        self.fallback.stop()
        self.shown = (apps, copy)
        self.changed.emit(apps, copy)

    def _show_bundled(self):
        if self.shown is None:
            self._show(self.bundled.apps() or [], self.bundled)

    def _finish(self):
        """End one refresh; a first visit that got nothing from the web stops waiting for it."""
        self.refreshing = False
        self._show_bundled()

    def _download(self, address, limit, done):
        """Fetch one small public file and call ``done`` with its bytes, or None on any failure.

        Replies are tracked in ``pending`` and handled by slots, as in ``selfhst``: PySide can crash
        when a closure connected to a reply is destroyed together with it.
        """
        # The catalogue's own host may move the file; it may not send this app anywhere else.
        reply = self.manager.get(public_request(address, QNetworkRequest.SameOriginRedirectPolicy))
        timer = QTimer(reply)
        timer.setSingleShot(True)
        timer.timeout.connect(reply.abort)
        timer.start(REQUEST_TIMEOUT_MS)
        self.pending[reply] = {'raw': bytearray(), 'limit': limit, 'too_large': False, 'done': done, 'timer': timer}
        reply.readyRead.connect(self._read)
        reply.finished.connect(self._finished)

    @staticmethod
    def _take(reply, item):
        """Move what has arrived into the buffer; a file over its limit is abandoned."""
        if len(item['raw']) + reply.bytesAvailable() > item['limit']:
            item['too_large'] = True
            reply.abort()
        else:
            item['raw'].extend(bytes(reply.readAll()))

    @Slot()
    def _read(self):
        reply = self.sender()
        item = self.pending.get(reply)
        if item:
            self._take(reply, item)

    @Slot()
    def _finished(self):
        reply = self.sender()
        item = self.pending.pop(reply, None)
        if item is None:
            return
        item['timer'].stop()
        if reply.error() == QNetworkReply.NoError:
            self._take(reply, item)
        succeeded = (reply.error() == QNetworkReply.NoError and not item['too_large']
                     and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200)
        reply.deleteLater()
        item['done'](bytes(item['raw']) if succeeded else None)

    def _manifest_arrived(self, raw):
        """Validate a downloaded manifest; when it is new, fetch its icons before using it."""
        try:
            apps = parse_catalog(raw) if raw is not None else None
        except CatalogError:
            apps = None
        if apps is None or raw == self.cache.manifest():
            self._finish()
            return

        icons = {}
        waiting = {app.icon for app in apps}
        if not waiting:
            self._store(apps, raw, icons)
            return

        def icon_arrived(name, image):
            waiting.discard(name)
            if image is not None and QPixmap().loadFromData(image, 'PNG'):
                icons[name] = image
            if not waiting:
                complete = all(app.icon in icons for app in apps)
                self._store(apps, raw, icons) if complete else self._finish()

        for name in list(waiting):
            self._download(QUrl(self.url).resolved(QUrl(name)), ICON_LIMIT,
                           lambda image, name=name: icon_arrived(name, image))

    def _store(self, apps, raw, icons):
        """Save the new catalogue and show it. A disk that cannot be written keeps the old one."""
        try:
            self.cache.save(raw, icons)
        except OSError:
            self._finish()
            return
        self.refreshing = False
        self._show(apps, self.cache)
