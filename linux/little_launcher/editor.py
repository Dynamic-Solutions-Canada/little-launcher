"""Regular native editor: Windows-reference toolbar, intrinsic preview and external Done."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout,
)

from . import i18n
from .dialog_focus import claim_default
from .item_editing import ItemEditingSession
from .item_toolbar import ItemEditToolbar
from .items_view import LauncherItemsView
from .launcher_card import LauncherCard


class ItemsEditor(QDialog):
    """The launcher at its real size, centred between the toolbar and Done.

    The window opens as tall as the launcher needs, up to MAX_HEIGHT, and scrolls beyond that. It grows
    with added items until the user picks a height, and never shrinks by itself.
    """
    WIDTH = 560
    MAX_HEIGHT = 620
    settings_requested = Signal(str)

    def __init__(self, controller, launcher, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.session = ItemEditingSession(controller, launcher, self)
        self.session.changed.connect(self.rebuild)
        self.setWindowTitle(i18n.t('prompts.launcherItems.title'))
        self.fitted_height = None  # The last height chosen here, to recognise one chosen by the user.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 8, 24, 24)
        layout.setSpacing(0)
        self.toolbar = ItemEditToolbar(self.session, parent=self)
        self.toolbar.settings_requested.connect(lambda: self.settings_requested.emit(self.original['Id']))
        layout.addWidget(self.toolbar)
        layout.addSpacing(16)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.viewport().setAutoFillBackground(False)
        layout.addWidget(self.scroll, 1)
        layout.addSpacing(16)
        footer = QHBoxLayout()
        footer.addStretch()
        self.done_button = done = QPushButton(i18n.t('common.done'))
        done.setMinimumWidth(90)
        done.clicked.connect(self.accept)
        footer.addWidget(done)
        layout.addLayout(footer)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.accept)
        self.rebuild()

    def showEvent(self, event):
        """Let Enter press Done; Qt would choose the first button, Add item."""
        super().showEvent(event)
        if not event.spontaneous():
            claim_default(self, self.done_button)
            self.scroll.setFocus()

    def _fit_height(self):
        """Make the window as tall as its content needs, unless the user has resized it."""
        if self.fitted_height is not None and self.height() != self.fitted_height:
            return
        layout = self.layout()
        margins = layout.contentsMargins()
        width = self.WIDTH - margins.left() - margins.right()
        preview = self.scroll.widget()
        needed = margins.top() + margins.bottom() + preview.height()
        if preview.width() > width:
            needed += self.scroll.horizontalScrollBar().sizeHint().height()
        for index in range(layout.count()):
            item = layout.itemAt(index)
            if item.widget() is not self.scroll:
                needed += item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height()
        height = max(self.fitted_height or 0, min(needed, self.MAX_HEIGHT))
        self.resize(self.WIDTH if self.fitted_height is None else self.width(), height)
        self.fitted_height = height

    @property
    def original(self):
        return self.session.original

    def rebuild(self):
        """Recreate only the intrinsic preview; the window never stretches the launcher."""
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.view = LauncherItemsView(self.original, editing=True, show_other=True)
        self.view.grows_both_ways = True
        self.session.wire(self.view)
        preview = LauncherCard()
        preview.setFocusPolicy(Qt.NoFocus)
        self.view.setParent(preview)
        self.view.move(1, 1)
        preview.setFixedSize(self.view.width() + 2, self.view.height() + 2)
        self.view.content_size_changed.connect(lambda _: preview.setFixedSize(self.view.width() + 2, self.view.height() + 2))
        self.scroll.setWidget(preview)
        self._fit_height()

    def add_item(self, kind=0):
        self.session.add_item(kind)

    def remove_column(self, index):
        self.session.remove_column(index)

    def edit_item(self, path):
        self.session.edit_item(path)

    def remove_item(self, path):
        self.session.remove_item(path)

    def step_item(self, path, delta):
        self.session.step_item(path, delta)

    def move_item(self, source, target, after=False, into=None):
        self.session.move_item(source, target, after, into)
