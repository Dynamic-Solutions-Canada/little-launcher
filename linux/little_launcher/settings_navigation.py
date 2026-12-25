"""The Settings window's page list: main pages at the top, the family's footer pages at the bottom."""
from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .launcher_card import ROW_RADIUS, paint_surface, surface_colors
from .symbols import symbol_icon

ROW_HEIGHT = 40
WIDTH = 240
INSET = 14
ICON_SIZE = 16
SYMBOL = Qt.UserRole + 1


class PageDelegate(QStyledItemDelegate):
    """Draws a page as Windows' navigation pane does: a quiet fill, and an accent mark on the open page."""

    def paint(self, painter, option, index):
        row = QStyleOptionViewItem(option)
        self.initStyleOption(row, index)
        if not index.data(Qt.UserRole):
            return  # The gap above the footer pages.
        colors = surface_colors()
        area = row.rect.adjusted(4, 2, -4, -2)
        selected = bool(row.state & QStyle.State_Selected)

        if selected or row.state & QStyle.State_MouseOver:
            paint_surface(painter, area, ROW_RADIUS, colors.selected)
        if selected:
            mark = QRect(area.left(), area.center().y() - 7, 3, 16)
            paint_surface(painter, mark, 1.5, colors.accent)
        by_keyboard = row.widget is not None and row.widget.window().testAttribute(Qt.WA_KeyboardFocusChange)
        if row.state & QStyle.State_HasFocus and by_keyboard:
            paint_surface(painter, area, ROW_RADIUS, edge=colors.accent, width=2)

        left = row.rect.left() + INSET
        if not row.icon.isNull():
            place = QRect(left, row.rect.center().y() - ICON_SIZE // 2 + 1, ICON_SIZE, ICON_SIZE)
            row.icon.paint(painter, place, Qt.AlignCenter)
            left += ICON_SIZE + INSET
        painter.save()
        painter.setFont(row.font)
        painter.setPen(colors.text)
        place = QRect(left, row.rect.top(), row.rect.right() - left - 4, row.rect.height())
        painter.drawText(place, Qt.AlignLeft | Qt.AlignVCenter,
                         painter.fontMetrics().elidedText(row.text, Qt.ElideRight, place.width()))
        painter.restore()


class SettingsNavigation(QListWidget):
    """One list, so arrow keys reach every page, with a gap that pushes the footer down."""
    page_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setFixedWidth(WIDTH)
        self.setMouseTracking(True)  # So the row under the pointer is known.
        self.setItemDelegate(PageDelegate(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._gap = None
        self.currentItemChanged.connect(self._changed)

    def add_page(self, key, text, symbol):
        """Append a page. ``key`` is the stable name that ``go_to`` and ``page_selected`` use."""
        item = QListWidgetItem(symbol_icon(symbol), text)
        item.setData(Qt.UserRole, key)
        item.setData(SYMBOL, symbol)
        item.setSizeHint(QSize(WIDTH, ROW_HEIGHT))
        self.addItem(item)

    def add_gap(self):
        """Pages added after this sit at the bottom of the window."""
        self._gap = QListWidgetItem()
        self._gap.setFlags(Qt.NoItemFlags)
        self._gap.setSizeHint(QSize(WIDTH, 0))
        self.addItem(self._gap)

    def refresh_icons(self):
        """Draw the icons again after the colours changed."""
        for row in range(self.count()):
            symbol = self.item(row).data(SYMBOL)
            if symbol:
                self.item(row).setIcon(symbol_icon(symbol))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.StyleChange:  # The application's sheet follows its colours.
            self.refresh_icons()

    def keys(self) -> list:
        """Every page's key, top to bottom."""
        return [key for key in (self.item(row).data(Qt.UserRole) for row in range(self.count())) if key]

    def go_to(self, key):
        """Select a page by its key."""
        for row in range(self.count()):
            if self.item(row).data(Qt.UserRole) == key:
                self.setCurrentRow(row)
                return
        raise KeyError(key)

    def current_key(self):
        """The selected page's key, or None before the first selection."""
        item = self.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _changed(self, item, _):
        key = item.data(Qt.UserRole) if item else None
        if key:
            self.page_selected.emit(key)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._gap is not None:
            pages = (self.count() - 1) * ROW_HEIGHT
            self._gap.setSizeHint(QSize(WIDTH, max(0, self.viewport().height() - pages)))
