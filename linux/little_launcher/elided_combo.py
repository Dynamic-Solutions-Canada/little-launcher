"""A dropdown that ends a long choice with an ellipsis, and whose list follows the style sheet.

With an application style sheet, Qt cuts the text off in the middle of a letter instead. Its default list also keeps
room for scroll arrows, and with two entries hides half of the second: ``combobox-popup: 0`` in app_style.py avoids it.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QStyle, QStyledItemDelegate, QStyleOptionComboBox, QStylePainter

# What the sheet in app_style.py takes on both sides of the text: padding, borders and the chevron.
_AROUND_TEXT = 44


class ElidedComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        # Qt's own delegate for this list ignores the sheet's row height and padding.
        self.setItemDelegate(QStyledItemDelegate(self))

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        room = self.width() - _AROUND_TEXT
        option.currentText = option.fontMetrics.elidedText(option.currentText, Qt.ElideRight, room)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)
