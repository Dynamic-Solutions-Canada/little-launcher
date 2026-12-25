"""Explicit public favicon preview with no browser state and bounded raster decoding."""
from urllib.parse import urlsplit
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QImageReader
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from . import i18n
from .document import DocumentError
from .public_request import public_request

MAX_BYTES=256*1024


def favicon_url(address):
    if not isinstance(address,str) or len(address)>8192:
        raise DocumentError(i18n.t('icons.website.needsAddress'))
    try:
        parts=urlsplit(address)
        if parts.scheme not in ('http','https') or not parts.hostname or parts.username is not None or parts.password is not None or any(character.isspace() or ord(character)<32 for character in parts.hostname):raise ValueError()
        result=QUrl();result.setScheme(parts.scheme);result.setHost(parts.hostname)
        if parts.port is not None:result.setPort(parts.port)
        result.setPath('/favicon.ico')
        if not result.isValid():raise ValueError()
        return result
    except ValueError:
        raise DocumentError(i18n.t('icons.website.invalidAddress')) from None


def decoded_image(raw):
    """Decode a bounded raster icon, taking the largest picture an ICO file holds. None when it is not usable."""
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:return None
    source=QBuffer();source.setData(QByteArray(raw));source.open(QIODevice.ReadOnly)
    reader=QImageReader(source)
    if bytes(reader.format()).lower() not in (b'png',b'ico',b'jpeg',b'webp'):return None
    best=None
    for _ in range(max(1,min(reader.imageCount(),32))):
        size=reader.size()
        if not size.isValid() or size.width()>1024 or size.height()>1024:return None
        image=reader.read()
        if image.isNull():break
        if best is None or image.width()>best.width():best=image
        if not reader.jumpToNextImage():break
    return best


def normalized_png(raw,texts=None):
    """The icon as a PNG of at most 64 pixels, or None. ``texts`` are stored in the file as PNG text."""
    image=decoded_image(raw)
    if image is None:return None
    image=image.scaled(64,64,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    for key,value in (texts or {}).items():image.setText(key,value)
    output=QBuffer();output.open(QIODevice.WriteOnly)
    return bytes(output.data()) if image.save(output,'PNG') else None


class SiteIconPreview(QObject):
    ready=Signal(bytes)
    failed=Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.manager=QNetworkAccessManager(self)
        self.manager.authenticationRequired.connect(lambda reply,auth:reply.abort())
        self.reply=None;self.raw=bytearray();self.generation=0
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.timeout)

    def fetch(self,address):
        self.cancel();self.generation+=1
        try:url=favicon_url(address)
        except DocumentError as error:self.failed.emit(str(error));return
        request=public_request(url)
        request.setRawHeader(b'Accept',b'image/png,image/x-icon,image/vnd.microsoft.icon,image/jpeg,image/webp')
        reply=self.manager.get(request);self.reply=reply;self.raw=bytearray()
        reply.readyRead.connect(self.read_ready)
        reply.finished.connect(self.finished_reply)
        self.timer.start(5000)

    @Slot()
    def read_ready(self):
        reply=self.sender()
        if reply is self.reply:self.read(reply)

    def read(self,reply):
        if self.reply is not reply:return
        if len(self.raw)+reply.bytesAvailable()>MAX_BYTES:
            self.cancel();self.failed.emit(i18n.t('icons.website.tooLarge'));return
        self.raw.extend(bytes(reply.readAll()))

    @Slot()
    def finished_reply(self):
        reply=self.sender()
        try:
            if self.reply is not reply:return
            self.read(reply)
            if self.reply is not reply:return
            self.timer.stop();self.reply=None
            content=str(reply.header(QNetworkRequest.ContentTypeHeader) or '').split(';',1)[0].strip().lower()
            valid=reply.error()==QNetworkReply.NoError and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)==200 and content in ('image/png','image/x-icon','image/vnd.microsoft.icon','image/jpeg','image/webp')
            image=normalized_png(bytes(self.raw)) if valid else None
            self.raw=bytearray()
            if image:self.ready.emit(image)
            else:self.failed.emit(i18n.t('icons.website.notFound'))
        finally:
            reply.deleteLater()

    def timeout(self):
        if self.reply:
            self.cancel();self.failed.emit(i18n.t('icons.website.timedOut'))

    def cancel(self):
        self.generation+=1;self.timer.stop();reply=self.reply;self.reply=None;self.raw=bytearray()
        if reply:
            reply.abort()
