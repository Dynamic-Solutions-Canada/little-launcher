"""Ready-made web launchers offered by the Add launcher menu.

`LittleLauncher/Models/WebLauncherPresets.cs` holds the same list for Windows; `test_web_presets.py` compares them.
A preset is only a starting point: the launcher made from it is an ordinary one, and nothing links it back.
"""
from dataclasses import dataclass

from .document import JsonObject, new_launcher

KEEP_RUNNING = 2  # WebHiddenPolicy: stay awake while hidden, so messages and mail can still notify.


@dataclass(frozen=True)
class WebPreset:
    """One service: its name, official address, first window size, and the symbol shown in the menu."""
    name: str
    address: str
    width: int
    height: int
    symbol: str = 'chat'

    def create(self, existing_names) -> JsonObject:
        """A new independent launcher for this service, numbered when its name is taken."""
        taken = {name.casefold() for name in existing_names}
        name, suffix = self.name, 2
        while name.casefold() in taken:
            name, suffix = f'{self.name} ({suffix})', suffix + 1

        launcher = new_launcher(name, web=True)
        launcher.pop('WebShowBookmarkBar')  # Decided by the number of bookmarks, as on Windows.
        launcher.update(ShowTitle=True, WebHomeUrl=self.address, WebFlyoutWidth=self.width,
                        WebFlyoutHeight=self.height, WebHiddenPolicy=KEEP_RUNNING,
                        WebBookmarks=[{'Name': self.name, 'Url': self.address}])
        return launcher


WEB_PRESETS = (
    WebPreset('WhatsApp', 'https://web.whatsapp.com/', 1000, 760),
    WebPreset('Google Messages', 'https://messages.google.com/web/', 1000, 760),
    WebPreset('Messenger', 'https://www.messenger.com/', 1000, 760),
    WebPreset('Discord', 'https://discord.com/app', 1100, 800),
    WebPreset('Teams', 'https://teams.microsoft.com/', 1200, 800),
    WebPreset('Gmail', 'https://mail.google.com/mail/', 1200, 800, 'mail'),
    WebPreset('Outlook', 'https://outlook.cloud.microsoft/mail/', 1200, 800, 'mail'),
)
