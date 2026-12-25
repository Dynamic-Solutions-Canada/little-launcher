> **Scope:** How each Linux screen compares with its Windows counterpart: what matches, and what differs and why.
> **Governs:** `linux/little_launcher/**` (screens), `linux/browser/chrome.*`

# Linux UI parity review

Windows source is the reference for layout, sizes, section order, wording and actions. The desktop supplies the palette, accent, font, icons, window decorations and file dialogs; the app draws its own controls (UI-16). This page describes the current source. The passes that led here, with their evidence, are in the [parity audit](notes/linux-parity-audit.md).

## Screen by screen

| Screen | Matches Windows | Still differs |
| --- | --- | --- |
| Main window and navigation | 240-pixel list with icons, the same pages in the same order, the last three at the bottom; page titles, descriptions, 960-pixel column, card sizes | The desktop's title bar, and no collapse button: the list always shows |
| Home | Section heading and icon cards | A line counting launchers and naming those another system owns. Windows shows this only on the cards |
| Launchers | Cards with icon, name, enable switch, move and delete, then Settings and Items rows; Add menu with icons and the same messaging and mail presets, which are added without opening anything; adding a plain launcher saves the launcher, opens its settings, then its items | No share button: launchers shared by link are not built on Linux. |
| Launcher settings | Width, section order, row wording, icon button, open and closed arrows, conditional rows, Done | No taskbar pinning, which is a Windows feature |
| Launcher items window | Title, toolbar, spacing, button sizes, centred launcher, empty message | Opens only as tall as it needs |
| Item form | Tabs, fields per item type, labels above fields, Add or Save | No browser or browser profile choice |
| Icon picker, position picker, name and bookmark prompts | Order, search above tabs, tile layout, pending until confirmed | The Symbols tab holds a small set: Windows draws from its own icon font, which Linux may not have |
| Cloud sync | Destination cards, automatic sync, actions, wording | Only OneDrive works. The others are listed as not available on Linux yet |
| Our other apps | Everything: same catalogue, order, texts and offline behaviour | Links open in a browser, and an app with a website opens that before its Store page |
| About | Identity, links and their order | Update controls, since Linux updates itself and Windows updates through the Store. No Diagnostics card, because Linux writes no log file |
| Settings | Startup, language and theme, then extensions and backup | A Desktop integration card: a switch, on by default, for opening launchers beside their tray icons on KDE, and on Ubuntu a button that allows web launchers. Backup covers launchers only. No storage cleanup, animation or reset rows |
| Shortcut flyout | Cell sizes, spacing, columns, group headings, title, solid background | No acrylic, by choice |
| Web launcher window | 34-pixel header, button order, title after the Home button, tabs, address row, centred bookmark bar, grouped menus | An address button in the header, and Minimize when it is a regular window. In a regular window the desktop's title bar shows the name, so the header does not repeat it |

## Differences kept on purpose

- **Solid backgrounds.** Linux desktops have no dependable equivalent of acrylic.
- **Colours come from the desktop.** Controls are shaped as on Windows (fills, a very faint edge in the light theme only, a line under text fields, toggle switches, an accent mark on the open page), but their colours are mixed from the desktop's palette and accent, so on KDE the app follows the user's colour scheme.
- **The Launcher items window** opens only as tall as its launcher needs, up to the 620 pixels Windows always uses. It grows with added items until the user resizes it.
- **Keyboard focus** is an accent line around a button or dropdown, not Windows' double outline. A mouse click shows it too, because Qt style sheets cannot tell the two apart. Rows, switches and the page list show it only for the keyboard.
- **Dialog buttons** keep the desktop's order.
- **Tray behaviour.** GNOME has no tray of its own, so launchers open as regular windows there. A click on a tray icon shows its menu on GNOME, so the menu starts with Open there; on KDE the click opens the launcher and the menu is the Windows one.
- **The font** is the desktop's.

## Verification

Render every screen in the private fixture (`linux/dev/launch.sh`), in both themes, and compare the pictures with the Windows XAML and `store-assets/microsoft/screenshots/`:

```bash
docker exec -e LITTLE_LAUNCHER_PRIVATE_FIXTURE=1 CONTAINER /work/in-session.sh python3 /source/linux/dev/preview_gallery.py --theme dark --output /work/gallery-dark
```

`--language` renders another interface language and `--only` one screen. Put a PySide6 from pip first on `PYTHONPATH` to check the packaged Qt instead of the distro's.

Then run the Python/Node suites, then the actual engine and compositor drivers in the authorized isolated Fedora fixture:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=linux python3 -m unittest discover -s linux/tests -v
node --test --test-isolation=none linux/tests/*.test.cjs
docker exec CONTAINER /work/in-session-fedora.sh python3 /source/linux/dev/verify_placement.py
docker exec CONTAINER /work/in-session-fedora.sh /opt/electron/electron /source/linux/dev/verify_web_ui.cjs
docker exec CONTAINER /work/in-session-fedora.sh python3 /source/linux/dev/verify_browser.py
```

API references: [Plasma popup coordinate conversion](https://github.com/KDE/plasma-workspace/blob/master/applets/systemtray/systemtray.cpp), [KWin scripting](https://develop.kde.org/docs/plasma/kwin/api/), [Electron WebContentsView adoption](https://www.electronjs.org/docs/latest/api/web-contents-view), [Electron window-open handler](https://www.electronjs.org/docs/latest/api/structures/window-open-handler-response).
