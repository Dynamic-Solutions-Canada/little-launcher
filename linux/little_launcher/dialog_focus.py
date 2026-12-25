"""Keyboard order for forms: start in the first field and reach the buttons last (UI-16)."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLineEdit, QPushButton


def _restore_auto_default(buttons):
    """Once the dialog is open, let Enter press each of these again while it has the focus."""
    for button in buttons:
        button.setAutoDefault(True)


def claim_default(dialog, default):
    """Make ``default`` the button Enter presses from a field, or none of them when it is None.

    Left alone, Qt gives that role to the first button that was made, whatever it does. Call it when the
    dialog is shown.
    """
    others = [button for button in dialog.findChildren(QPushButton) if button is not default]
    claiming = [button for button in others if button.autoDefault()]
    for button in others:
        button.setAutoDefault(False)
        button.setDefault(False)
    if default is not None:
        default.setDefault(True)
    QTimer.singleShot(0, dialog, lambda: _restore_auto_default(claiming))


def fields_before_buttons(dialog, layout, buttons):
    """Make Tab reach ``buttons`` last, and focus the first usable text field.

    ``buttons`` is a button or a button box, and ``layout`` the one that ends with it. Qt orders
    widgets by when they joined the window, and forms here make their buttons before their owner adds
    the fields. ``setTabOrder`` has no effect in that arrangement, so the buttons join again. Call it
    when the dialog is shown, once all its fields exist. A field that already has the focus keeps it.
    """
    focused = dialog.focusWidget()
    default = next((button for button in dialog.findChildren(QPushButton) if button.isDefault()), None)
    layout.removeWidget(buttons)
    buttons.setParent(None)
    layout.addWidget(buttons)
    buttons.show()
    claim_default(dialog, default)  # Leaving the window made Qt forget it.

    if focused is not None and focused is not buttons and not buttons.isAncestorOf(focused):
        return
    widget = dialog.nextInFocusChain()
    while widget is not dialog:
        if isinstance(widget, QLineEdit) and widget.isEnabled() and widget.isVisibleTo(dialog):
            widget.setFocus()
            return
        widget = widget.nextInFocusChain()
