"""Asking the user to let web launchers run where Ubuntu blocks their browser, and undoing it again."""
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox

from . import i18n
from .sandbox_permission import SandboxPermission


class SandboxPrompt(QObject):
    """The questions around ``SandboxPermission``. ``window`` owns them."""

    # The rule counts only for programs started after it was added.
    restart_requested = Signal()
    changed = Signal()

    def __init__(self, window, permission=None):
        super().__init__(window)
        self.window = window
        self.permission = permission or SandboxPermission(self)
        self.permission.finished.connect(self._finished)
        self.asking = False
        self.removing = False

    def ask(self):
        """A web launcher was opened and cannot run: offer what helps. A second click does not ask twice."""
        if self.asking or self.permission.process:
            return
        self.asking = True
        try:
            if self.permission.awaits_restart():
                if self._question('linuxSandbox.restartTitle', 'linuxSandbox.restartMessage', 'linuxSandbox.restart'):
                    self.restart_requested.emit()
            elif self._question('linuxSandbox.askTitle', 'linuxSandbox.askMessage', 'webPermissions.allow'):
                self._run(removing=False)
        finally:
            self.asking = False

    def toggle(self):
        """The button in Settings: allow it, or take the rule away again."""
        if not self.can_remove():
            self.ask()
            return
        answer = QMessageBox.question(self.window, i18n.t('linuxSandbox.removeTitle'), i18n.t('linuxSandbox.removeMessage'),
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self._run(removing=True)

    def can_remove(self):
        """A rule is there and does something; one for a file that has moved is replaced instead."""
        return self.permission.present() and (self.permission.awaits_restart() or not self.permission.blocked())

    def _question(self, title, message, accept):
        box = QMessageBox(QMessageBox.Question, i18n.t(title), i18n.t(message), parent=self.window)
        yes = box.addButton(i18n.t(accept), QMessageBox.AcceptRole)
        box.addButton(i18n.t('linuxSandbox.notNow'), QMessageBox.RejectRole)
        box.setDefaultButton(yes)
        box.exec()
        return box.clickedButton() is yes

    def _run(self, removing):
        self.removing = removing
        try:
            self.permission.remove() if removing else self.permission.allow()
        except ValueError:  # A path no rule can name.
            self._finished(False, False)

    def _finished(self, worked, cancelled):
        self.changed.emit()
        if worked and not self.removing:
            self.restart_requested.emit()
        elif not worked and not cancelled:
            key = 'linuxSandbox.removeFailed' if self.removing else 'linuxSandbox.addFailed'
            QMessageBox.warning(self.window, i18n.t('linuxSandbox.title'), i18n.t(key))
