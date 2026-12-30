# Little Launcher for Linux

Little Launcher for Linux provides native Qt desktop controls and a sandboxed Electron web engine alongside the Windows app. Download the x64 AppImage from [GitHub Releases](https://github.com/Dynamic-Solutions-Canada/little-launcher/releases/latest). AppImage is the only Linux format, targeting Debian 12 / Ubuntu 24.04 LTS or newer. Make the downloaded file executable, then run it from a writable location where you want to keep it. About provides update checks and explicit download, install and restart; login startup defaults on and can be disabled in System.

KDE is the primary desktop target. On KDE, flyouts open beside their tray icons through a small KWin script, which Settings can turn off. GNOME needs a tray extension and uses regular windows where anchored integration is unavailable. OneDrive sign-in needs an available desktop Secret Service wallet. See [AppImage delivery](#linux-appimage-delivery) for runtime requirements and [the root README](../README.md#linux-desktop-support) for platform differences.

## Development

The agreed product requirements are in [the Linux design](../docs/linux-design.md); component ownership is in [the Linux architecture guide](../docs/linux.md). The sections below document development workflows and qualification history.

Native Qt Widgets supply Settings, shortcut flyouts, item editing, dialogs, desktop colors, fonts, controls, and popup surfaces. A separate Electron 45 process supplies the browser engine. The Windows layout reference remains authoritative: Settings defaults to 900 × 700 logical pixels, web launchers to 480 × 720, large icons to 80 × 84 cells, and small icons to 40 × 40 cells. Native decoration and desktop metrics can change the outer frame.

## Run and verify

The isolated development desktop is preferred. It never mounts the host display, session bus, home directory, or browser profiles. The original Debian fixture is GPU-free. The Fedora fixture accepts an explicitly selected GPU render device for portal streaming qualification; it never receives a primary DRM node or display control.

```bash
npm ci --prefix linux/browser
node linux/browser/node_modules/electron/install.js
linux/dev/launch.sh
```

`launch.sh` prints the exact owned container and private evidence directory. Stop only that container when finished. To reuse an existing Electron distribution, set `LITTLE_LAUNCHER_ELECTRON_DIST` to its distribution directory before launching. The image uses distro Qt bindings and matching KDE integration plugins, avoiding mixed Qt ABIs.

Within that container:

```bash
docker exec CONTAINER /work/in-session.sh sh -c 'PYTHONPATH=/source/linux python3 -m unittest discover -s /source/linux/tests -v'
docker exec CONTAINER /work/in-session.sh python3 /source/linux/dev/verify_browser.py
docker exec CONTAINER python3 /work/capture.py /work/desktop.png
```

`npm run test:linux` runs every Python test, native Qt checks included, in the container the AppImage is built in, so with the Python and Qt that ship, then the Node suites on the host. It needs Docker, and a skipped test fails it. It has no screen, so it does not establish acceptance on a desktop. The browser qualification uses disposable localhost pages and an explicit Chromium fake media device. It verifies actual remote isolation, permission denial, local cookie partitions, persistence, hidden-page sleep, and startup/lifecycle behavior. It never uses a real account or physical microphone.

A source launch needs distro PySide6 QtWidgets/QtNetwork/QtDBus, dbus-next, and the locked Electron distribution. Use `npm run start:linux` only when desktop interaction is authorized. Native launches create an app-owned autostart entry by default; the user can disable it in Settings. Development fixtures pass `--no-autostart` and store all data under their private `/work` directory.

Development dependencies: Electron 45.8.0 is locked under `linux/browser/`. OneDrive sign-in also needs the distro `secret-tool` (`libsecret-tools` on Debian, `libsecret` on Fedora) and a desktop Secret Service wallet. The original isolated KDE qualification fixture uses Qt/PySide6 6.8.2 and Plasma 6.3.6; the Fedora 44 fixture uses Qt/PySide6 6.11.2 and Plasma 6.7.5, with matching distro integration plugins and explicitly authorized render-device access. The private Fedora QA drivers also use distro PyWayland and Pillow. None of these are bundled with the app.

## Data and integration

`~/.config/little-launcher/settings.json` retains the full launcher document. `linux.json` stores machine preferences separately. Browser sessions live under the private data directory's `browser/` tree. Profile changes retain previous partitions. Shortcut launchers belong to their creating OS through Platform. Legacy untagged shortcut launchers belong to Windows. Foreign launchers remain in the list disabled; supported launchers show/edit all items with no per-item OS controls. Web launchers are shared across systems. Missing local applications remain visible and explain failures when opened. Import merges launcher IDs and never removes unrelated local launchers. Export writes the full portable launcher envelope, including hidden rows and extension identities when known, without global credentials or browser sessions. The shared native item view also handles the regular editor, which matches the Windows 560 × 620 logical-pixel editor size and saves each edit immediately. The installed-application picker uses the XDG application catalog; extra arguments are never silently ignored for desktop entries.

Each launcher owns one StatusNotifierItem connection and native desktop menu. On KDE, the app loads its own KWin script while it runs; it is on by default, with a switch in Settings. It positions mapped windows from activation coordinates, clamps them to the output work area, and preserves transient dialogs when dismissing web flyouts. It never queries a later pointer or repositions a returning parent. GNOME currently uses the labelled regular-window mode; GNOME anchored integration remains unfinished.

Ordinary hidden web pages freeze and later unload. Keep running starts without opening a window and retains background timers. Downloads, upload requests, audio, sign-in popups, and granted media access protect against automatic sleep/unload. Camera/microphone and screen-capture permission protects conservatively until document navigation or reload, including silent calls. Quit asks before interrupting protected activity. The real KDE portal source picker opens and preserves parent placement in the private fixture. The original GPU-free Debian fixture could not stream with QPainter. The Fedora 44 GPU fixture now receives real screen video through the KDE portal and blocks unconfirmed quit during capture. This verifies capture of the isolated virtual desktop, not the physical user session. Modern `WebHomeUrl` is independent of the bookmark collection. The native add-current-page dialog and bookmark folders preserve that separation. Right-click a bookmark for Windows-ordered navigation, rename/address, copy, home, move and removal actions. Ctrl/Shift/middle-click opens it in a new tab. Right-click an empty part of the bar to add an address or folder. Folder menus support rename, nested folder creation and Edit contents for their saved children. These actions keep unrendered entries and unknown metadata, reject stale menu/dialog saves, and return focus to the existing browser window. Rejected self/descendant moves cannot create folder cycles. Permission decisions are local to the running engine and are asked again after restart. Capture-ended precision, notification click routing, folder/overflow drag overlays, persisted favicon caching and physical drag acceptance and complete service workloads remain unfinished.

## What the app contacts

There is no telemetry. The app makes these requests of its own:

| When | Address | Why |
| --- | --- | --- |
| Our other apps is opened | `raw.githubusercontent.com` (the public apps-promo repository) | The current list of apps and their icons. No cookies or user data |
| An update check, by hand or when automatic checks are on | GitHub Releases for this repository | A newer AppImage |
| OneDrive sync is signed in | Microsoft sign-in and Microsoft Graph | Launcher sync |
| The icon library is opened in the icon picker | `raw.githubusercontent.com` and `cdn.jsdelivr.net` (selfh.st icons) | Service icons |
| A website icon is requested, or a bookmark bar is shown | The site itself, or the icon address its page names | Its icon |

Web launchers contact the pages you set them to, like any browser.

## Linux AppImage delivery

AppImage is the only offered Linux format. `linux/packaging/build.py` builds x64 on Debian 12 (glibc 2.36); the minimum target is Debian 12 / Ubuntu 24.04 LTS or newer. The image bundles private Python 3.11, PySide6-Essentials/Qt 6.11.2, dbus-next, Electron 45, Secret Service and Qt D-Bus client tools, and redistribution notices. Host graphics drivers, glibc and C++ runtime remain external. Source development continues to use distro Qt. A desktop Secret Service wallet is required for OneDrive; tokens never enter the image or settings.

```bash
npm ci --prefix linux/browser
node linux/browser/node_modules/electron/install.js
npm run package:linux -- --engine-dir linux/browser/node_modules/electron/dist --output .artifacts/linux-appimage
chmod +x LittleLauncher-<version>-linux-x64.AppImage
./LittleLauncher-<version>-linux-x64.AppImage
```

The container receives source and engine read-only and assembles without network. The official type-2 runtime is size/hash locked in `runtime-lock.json`; changes require a reviewed lock update. Zstd payload extraction and relocated imports are checked. The private AppDir is a qualification intermediate, not another delivery format. No RPM/DEB builder is offered. ARM64 remains a future build target.

First production launch registers app-owned user menu entries/icon and enables login startup by default. Settings can turn startup off; that choice survives updates. Entries point at the stable AppImage file, never its temporary mount. When Gear Lever or AppImageLauncher already added a menu entry for the file, the app hides its own (`menu_entries.py`, app-standards DIST-15), so the menu shows one. Keep the image in its intended writable location. Preview setup stays disabled and never enables real startup. On KDE the app loads its KWin script while it runs, unless the user turned that off in Settings; nothing is installed into the desktop's settings.

About offers Check for Updates, Download, and Install and Restart. Automatic checks default on (after startup, then every six hours); downloads and installation require explicit actions. Only newer stable releases from the fixed GitHub repository, matching the exact platform asset name, declared size and SHA-256 digest, are accepted. Downloads are bounded and staged beside a writable, owned, nonsymlink AppImage. Installation waits for normal sync/browser shutdown, releases the instance lock, revalidates the payload and destination, retains `.AppImage.previous`, atomically replaces the image, then restarts with the same data directory. A declined protected-page quit cancels restart intent. Ordinary exit discards a staged download. Immediate execution failure restores the previous image; later startup crashes are not automatically detected. Source and read-only launches can check but cannot self-update. Check preference, startup, browser sessions and positions remain device-local.

The reusable `linux-appimage.yml` builds/extracts the image and checks bundled imports; `build-msix.yml` attaches AppImage and checksum alongside Windows assets. No workflow or release was published during local development. A private GPU-enabled Fedora KDE session verifies the real type-2 extract-and-run path, native Wayland, browser seccomp, default startup, stable menu entries, actual file replacement/restart, retained cookie/settings and startup-off choice. Replacement uses an identical payload with synthetic release metadata; it is not a live GitHub upgrade. FUSE mount mode and native Ubuntu desktop policy acceptance remain separate qualification work. The private Qt runtime does not load host KDE plugins across Qt ABIs; the packaged screenshot currently uses its fallback widget style. Full KDE theme-plugin fidelity remains a release gate, separate from the distro-Qt source preview.

## Remaining product gates

OneDrive personal-account sign-in, manual sync and opt-in automatic sync are implemented for source-preview testing. Other providers and shared-launcher transports are not enabled in this build. Windows now has source changes for whole-launcher Platform ownership and portable icon previews, but full WinUI compilation/native acceptance requires the Windows build bridge; the isolated .NET model/reorder suite alone does not qualify the UI. Windows active-call/capture/transfer and quit protections remain unfinished. Automatic sync is off by default and requires a downloaded OS-preserving writer marker; encountering an older writer pauses it. Windows native qualification and live account/service acceptance remain release gates. Remaining gates stay open on the Progress dashboard.

## Retained development evidence

The local review packet is under ignored `.artifacts/linux-native/`, with native KDE screenshots, sampled placement results, test results, development packages, and a verification report. The packaged Electron engine passed all eleven real-browser checks. All 25 Python checks passed with native Qt available; the host-only command skips nine Qt checks and also passes four Node lifecycle checks. The standalone .NET model/reorder suite passed 42 checks, without establishing WinUI compilation.

## Fedora KDE qualification

Development resumed on Fedora 44 KDE on October 29, 2026. All 25 Python checks pass with native PySide6/Qt 6.11.2. In the isolated Fedora fixture, Plasma/KWin 6.7.5 uses OpenGL on the explicitly passed RX 9070 render device, Mesa 26.2.5. All eleven real Electron checks pass. The portal test receives two 1280 × 800 video frames with nonuniform pixel data and confirms that unconfirmed quit remains blocked during capture. The app-owned KWin helper loads and anchors the window on Plasma 6.7. Physical desktop acceptance remains separate.

Use the Fedora fixture only when render-device access is authorized:

```bash
LITTLE_LAUNCHER_ELECTRON_DIST=/path/to/electron/dist linux/dev/launch-fedora.sh --render-device /dev/dri/renderD128
# Use the container identity printed by launch-fedora.sh.
docker exec CONTAINER /work/in-session-fedora.sh python3 /source/linux/dev/verify_browser.py
docker exec CONTAINER /work/in-session-fedora.sh python3 /source/linux/dev/verify_portal.py
docker exec CONTAINER /work/in-session-fedora.sh python3 /source/linux/dev/capture_wayland.py /work/desktop.png
```

The portal test needs a click on its own page followed by a selection in the private KDE chooser. Use `private_input.py click X Y` through the same private-session wrapper. The fixture grants its disposable Python interpreter only the KDE test-input and screenshot interfaces; these grants are never installed on the host or shipped in the app. Bindings are generated from the retained KDE protocol XML. `capture_wayland.py` reads the private compositor's screenshot descriptor without connecting to the user's compositor. The container disables SELinux labelling for its explicitly listed mounts and render device, retains its other limits and capability restrictions, and remains disposable.

Historical RPM qualification remains under ignored `.artifacts/linux-native/fedora-packages/`; it is superseded by AppImage-only delivery and is not offered as a current build target.

Fedora evidence is retained under ignored `.artifacts/linux-native/fedora-evidence/`. The previous host's Progress dashboard was not migrated, so a continuation run records the remaining work on this host. Windows compilation remains deferred at Ryan's request.

The bookmark-editing continuation raises the checks to 30 Python and seven Node cases. Actual private KDE menu-to-dialog editing and move-to-folder were exercised with an unrendered legacy bookmark before the clicked row: the saved row was correct, its extra metadata survived and home stayed unchanged. Screenshots and the runtime result are retained in the Fedora evidence packet. The desktop fixture now probes the new compositor and tray services, rather than trusting stale socket files after a restart.

## Authorized real-desktop preview

`linux/dev/preview_desktop.py --engine /path/to/electron` opens representative Settings and tray launchers on the current user desktop. Run it only with explicit desktop-preview authorization. It uses a disposable data directory, does not call the production autostart setup, and disables System controls that could change login startup or install desktop integration. The sample website shortcut uses its own app window instead of the user's browser. Quit through a preview tray menu. No KWin helper is silently installed; without an existing helper, launchers use the labelled regular-window fallback. This driver is separate from the isolated fixture and must never be used to bypass its host-access boundary.

On October 29, the explicitly authorized Fedora desktop preview registered both owned tray icons and started the browser. Its two renderer processes used seccomp filtering with no `--no-sandbox` flag. Existing Little Launcher settings and its autostart entry matched their pre-launch fingerprints. This establishes preview startup and isolation, not user approval of native appearance, physical single-click behavior or anchored placement. The preview remains open for user inspection, with all application and browser data under its private temporary directory.

## Shortcut layout fidelity

The shortcut flyout and editor now use the Windows renderer's dimensions and packing rather than generic Qt group boxes. List rows are 32 pixels, large cells 80 × 84 with two-line labels, small cells 40 × 40, and groups are plain headers. The regular editor uses 24-pixel side/bottom padding, natural-width Add actions, a separate settings button, a compact preview and external Done. The flyout pencil edits in place with a floating compact toolbar. Native KDE menu painting supplies corners/colors; the helper keeps the toolbar above/below its owner without taking focus. Add/rename group uses a compact single-name prompt. Empty columns/groups remain drag targets; hidden source rows and metadata survive every save.

Run `preview_shortcut_layout.py --mode 0|1|2 --surface editor|flyout|edit` inside the private fixture to inspect the shared layouts. The current evidence is under ignored `.artifacts/linux-native/shortcut-layout/`. This revision has 38 Python checks and seven Node cases, plus actual private KDE drag/drop, group creation and toolbar/Done checks. Windows source defines the reference dimensions; no current Windows native build or pixel-identical cross-platform claim is implied. Physical preview refresh and temporary helper loading require their explicit authorization. Existing installed helpers need the System setup action repeated to obtain the updated toolbar/resize behavior.

The real Fedora KDE preview was subsequently refreshed with explicit permission to load a transient helper scoped to its seeded preview IDs. It reached its main loop after confirming helper load, re-registered both owned tray icons, and retained its preview data and saved KDE/app-setting fingerprints unchanged. The helper is not installed and unloads on normal Quit. User visual acceptance remains pending.

## November 1 UI review

The user rejected the earlier shortcut/web preview as below Windows UI parity. [The current comparison](../docs/linux-ui-parity.md) records the corrected surfaces and the remaining gaps explicitly. This revision fixes overflow-click anchoring and horizontal-panel corner classification, adds Move to destinations and an embedded application/source-tab item form, and adds 34-pixel web header/address/tab/bookmark rows, real sandboxed tabs, navigation state, native grouped quick menus, bookmark overflow and sectioned native settings. Per-tab activity remains protected when another tab is selected; lifecycle transitions are serialized and delayed old-view destruction cannot remove a restored tab.

44 Python checks, thirteen Node cases, eleven real-browser checks and the dedicated real-engine web UI driver pass. A scoped private KWin observer confirms an interior activation opens directly above its point rather than at the monitor edge. These checks establish the listed behaviors; broader visual/feature parity and physical desktop acceptance remain open. The test drivers are `dev/verify_placement.py` and `dev/verify_web_ui.cjs`; both reject use outside the private fixture.

The physical 150% desktop exposed native-pixel SNI coordinates outside KWin’s logical output. The helper protocol now marks/converts those coordinates with KWin output scale and respects KDE’s XwaylandClientsScale choice. A 150% private-compositor observer confirms actual placement; the refreshed real preview retains its data and unchanged saved settings. Passive navigation/scroll/editor frames were removed after hover-outline feedback. Real PipeWire sharing and quit protection were reverified after the tab changes.

## Launcher card layout correction

The Launchers page now follows the Windows card builder directly: a centered column up to 450 logical pixels, a 24-pixel heading, description and left-aligned Add Launcher, then cards with 16-pixel padding and 8-pixel spacing. The icon/name header carries small move-up/down/delete actions. Settings precedes Items; the Items row has an independent 40-pixel sibling ellipsis for bulk operations. There is no separate Open row. Native two-line action buttons use trailing chevrons and 12/10 content padding rather than Qt command-link leading arrows. The whole page scrolls, including its heading and creation controls.

Bulk export writes the complete item list, including foreign rows and unknown metadata. Import offers Replace/Append, validates the full recursive data and rejects stale saves; read-only editing/import remains blocked while export is available.46 Python checks pass. Offscreen Breeze screenshots at 900 and620 pixels wide are retained under ignored `.artifacts/linux-native/launcher-cards/`; they are native Linux source-based comparisons, not rendered Windows acceptance. The previous RPM predates this card-only revision; the source preview uses the revised cards.

## Launcher settings layout and shortcut dismissal

Launcher Settings now has its own `launcher_settings.py` form, using the Windows 560-pixel width, 24/8/24/24 body padding, 12-pixel section/row spacing and a single Done footer. Native section headers are left aligned with disclosure arrows on the right. Label/subtitle pairs use 14/12-pixel native fonts; controls remain natural height on the right, while the web address spans a separate full-width row. Size uses one width × height row. Regular Window belongs to Behavior, tab visibility precedes address visibility in Appearance, and web-only sections are hidden for shortcuts. List mode hides Icons Per Row; non-idle policies hide Unload After. Type switching retains the full launcher content. Done, Escape and title-bar close apply the staged form through the existing guarded controller; finishing a name/address field with Enter leaves the form open. Other item/bookmark dialogs keep their Save/Cancel contracts. This is layout alignment, not full Windows settings feature coverage or live-on-every-toggle persistence.

The shortcut helper now explicitly focuses a newly mapped shortcut flyout and provides the same compositor dismissal fallback already used by web launchers. Native shortcut editing and owned menus/forms carry the existing owned protocol flag so they stay open. Ordinary click-away dismisses without moving a returning parent. `dev/verify_shortcut_dismissal.py` uses a separate foreground test application and actual input inside the private compositor; it verifies initial focus, click-away hiding and edit-mode persistence. That fixture also passed against the prior helper, so it does not reproduce every aspect of the user's long-running desktop failure; real desktop acceptance remains open. 49 Python checks and 13 Node cases pass. Breeze source-preview renders and runtime evidence are retained under ignored `.artifacts/linux-native/settings-layout/`. The prior RPM predates this source-preview revision.

## Group containers and drag behavior

Shortcut groups now have real native widget containers that own their header and rendered children. They keep the same normal/edit item geometry. Full-group hover/source outlines replace the misleading standalone header-button treatment. A bounded drag identity card names the group and its saved child count. `ItemGroup` resolves every header/child/blank-area event against the same full bounds: up to 8px at the outer top/bottom inserts beside the group; the interior targets children. Group drags use the destination group's full midpoint and never nest. Child priority, inset end cues and whole-group feedback remain passive and do not reflow content. Header or blank-group-space dragging moves the full source collection, including hidden rows and unknown metadata.

55 Python checks and 13 Node cases pass. Actual private compositor drags verify whole-group reordering across another group's child area, extracting a child through the outer band, and appending into a header in Icons/List/Small Icons and both regular/flyout hosts. `dev/verify_group_drag.py` and `dev/compositor_probe.py` use actual KWin client geometry because Wayland widget mapToGlobal cannot supply desktop input coordinates reliably. `dev/verify_shortcut_dismissal.py` also verifies foreign-app click-away, edit persistence, actual non-activating toolbar Done, activation restoration and the next outside click. KWin handles the native-only one-shot focus request without repositioning the popup.

Destination caret/group feedback updates during dragging. On the verified Qt Wayland build, changing an active QDrag pixmap does not update its displayed caption, so the identity card keeps its initial text; Windows' changing destination caption remains an explicit gap. The source preview is refreshed with these changes; the earlier RPM predates this revision. Evidence is under ignored `.artifacts/linux-native/group-containers/`.

## Test with real OneDrive launchers

Open **Cloud sync → Sign in to OneDrive**, complete sign-in in the system browser, then choose **Download from OneDrive**. This uses the same personal-account app folder as Windows. The launcher list is replaced only after backing up the current full document under the active data directory's `backups/`. Browser profiles, login startup and disabled-launcher choices remain local. Account tokens are saved only through the desktop Secret Service wallet (`secret-tool`); there is no plaintext fallback. Signing out forgets this device's tokens, without revoking the account or deleting cloud data.

Older Windows envelopes can be downloaded for inspection. Upload and automatic sync stay blocked until the downloaded file advertises the updated OS-preserving writer. Once eligible, upload compares the previously reviewed cloud revision and uses Graph's conditional session API. Conflicts preserve local edits and require another download/review; automatic sync pauses after errors rather than repeatedly prompting. The default is manual sync. Per-launcher shared sync and additional providers remain unfinished.

On a launcher's card in **Settings → Launchers**, turn off **Enabled on this device** to close that launcher, hide its tray icon and prevent its saved Keep running policy from starting a page here. Linux confirms interruption of activity. This setting acts immediately, stays in `linux.json`, and does not change any other device. Re-enable it to reuse the same launcher and browser profile. The disabled status remains visible on its Settings card.

Updated Windows payloads embed custom image bytes. Existing path-only cloud copies need a fresh upload from the updated Windows source on a device that still has those files (or after choosing them again). Unsupported Windows Fluent glyph rendering remains a separate Linux UI gap. The real preview remains disposable; its helper now scopes unique native/browser app identities and tracks downloaded launcher IDs, so those launchers can use anchored flyouts too.

Verification for this revision: 71 Python cases, 7 linked-production Windows sync/model cases and 12 isolated real-browser checks pass. Node policy suites also pass. Full WinUI compilation and live Microsoft-account/wallet acceptance remain unverified. Existing package artifacts predate this source change; packaging metadata now includes libsecret, but no package was rebuilt or installed for this revision.

## Imported-launcher parity audit

The Cloud Sync page now follows the Windows provider-card/account/automatic-control/action layout. Signed-in account state persists visibly, Sign in and Sign out switch appropriately, and a failed reauthentication keeps the old account. Other provider backends remain explicitly unavailable. Home, Settings and About use shared scrolling reference margins/cards; native theme/startup controls and backup/source actions sit in their corresponding sections. The preview disables real startup/integration writes while leaving its other Settings controls reviewable.

Imported Windows custom-icon paths display a filename rather than an unbreakable full Windows path. Label columns can shrink, and a synthetic Windows-path regression confirms a 560px form with its content exactly matching its viewport at normal and narrower widths. Web Settings and menus add supported zoom/anchor/size-memory/mode/reload/link/focus-loss controls and native browsing-data/permission actions. Profile maintenance is guarded against staged profile changes and protected work. Full gallery, browser bookmark import, saved logins, fullscreen/video fitting, remembered positions and extensions remain open.

The browser advertises the actual bundled Chrome/Chromium version in HTTP and JavaScript, with truthful Chromium client hints. Both hosts explicitly select Wayland. KWin confirms actual native XdgToplevelWindow clients for a downloaded shortcut and a preloaded web launcher at their activation points. Preloading no longer loses the first-open anchor, and mode changes retain the page. A hidden navigation finishes loading before freeze/idle unload. Personal sessions are retained in their existing partitions; browsing-data clearing was tested only on disposable localhost data.

83 Python tests, 21 Node cases, all 12 real-browser lifecycle checks, expanded real-engine UI checks, synthetic loopback auth and compositor placement pass. The [audit packet](../docs/notes/linux-parity-audit.md) records screenshots, covered behaviors and remaining gaps. The supplied Electron main-process exception is reproduced and fixed, and signed-in service compatibility still needs retesting. Existing package artifacts predate this source revision; full WinUI compilation remains deferred.

The exact service-worker crash reported in the follow-up screenshot is now covered by a real renderer test: requests without a `webContentsId` complete safely, and uploads retain session-scoped lifecycle protection. Fresh unsigned-in WhatsApp reaches QR login and the configured Edsby public HTTPS origin loads without an unsupported-browser message. The Home Assistant demo entry loads, but the full signed-in Home Assistant workflow remains unverified.


## Bookmark icons and regular-window placement

**Launcher Settings → Appearance → Bookmark Icons Only** hides labels across the bar. Right-click empty bar space for **Icons only**, or an entry for **Icon only**. The global setting takes precedence without replacing individual choices. Full names/addresses remain in tooltips; folders and unavailable favicons use stable native-style vector fallbacks. Direct same-site favicons are fetched without credentials into a bounded memory cache and never overwrite synced bookmark metadata or follow foreign `IconPath` files.

Regular windows keep KDE's titlebar and window buttons; duplicate custom title/window controls are hidden. The temporary or installed KWin helper now applies **Opens At** to regular windows too, including Bottom center. A regular window keeps its normal taskbar and focus/stacking behavior. The helper places its native frame before activation, then Electron restores the human window title. The preview reloads its transient helper during a normal refresh.

84 Python and 22 Node checks pass. The actual renderer checks cover icons, tooltips, overflow, inherited choices and favicon trust bounds. Native Wayland compositor evidence verifies a decorated regular window at Bottom center. See [the updated audit](../docs/notes/linux-parity-audit.md) for remaining bookmark, tab and other Windows features.


## Bookmark and tab context actions

Bookmark menus now separate **Rename** and **Edit address**, and include **Open**, **Open in new tab**, **Copy address**, **Open in browser** and **Set as home page**. Setting home copies only the URL and never reorders the bar. Read-only launchers retain navigation commands with editing disabled. Stale menus cannot change another row or overwrite a newer home setting.

Right-click a tab for Windows-reference reload/duplicate/address/bookmark/close commands. Duplicate opens in the background. Close other tabs retains protected-work confirmations; declining keeps that tab open. **Reopen closed tab** and **Ctrl+Shift+T** use local in-memory history of up to20 closed URLs. History and open-tab restoration across engine restarts are different features; persisted session restoration remains unfinished. Tab close buttons reveal on hover or keyboard focus without changing geometry.

86 Python and24 Node cases pass. `dev/verify_context_actions.cjs` uses only the private compositor and disposable localhost pages, including a real pending POST to verify Close other tabs protection. The current source preview includes these changes; package artifacts still predate them. See [the audit](../docs/notes/linux-parity-audit.md) for remaining drag/import/session and wider feature gaps.


A tool-launched KDE preview fills in a missing `KDE_SESSION_VERSION=6` before Qt starts. Otherwise `xdg-open` can choose the obsolete `kfmclient` route and fail to open OneDrive sign-in, despite a working default browser. An existing session value is preserved and other desktops are unchanged. A rejected Qt browser handoff now cancels that attempt and reports a clear error while retaining an existing account. Async failures inside an external opener still depend on the desktop's diagnostics.


## Second Windows parity audit

Web titlebars now use each launcher's rendered icon, including custom images; native Launcher Settings, shortcut flyouts and item editors use the same resolver. The isolated Wayland screenshot verifies two different titlebar icons without installing desktop entries.

Tab addresses/order/selection now survive restarts in device-local `web-sessions.json`, outside launcher settings and cloud sync. Normal-policy background tabs restore on selection; Keep running restores all pages. Explicitly closing the final tab clears its saved session and hides the window. Idle unloading preserves saved addresses. Corrupt session files are preserved, and the store is bounded. Only HTTP(S) addresses are saved; blank tabs are temporary. Reopen history is separately bounded to ten URLs in memory, matching Windows.

Launcher Settings now applies completed edits immediately when attached to the controller; stale forms reject further saves. Blank tabs temporarily show the address bar without enabling it permanently. Added tab favicons and the remaining numbered-tab/bookmark/external/shortcut-sheet keys. Physical Ctrl+wheel acceptance is still open because synthetic wheel input did not reach the private renderer hook.

Drag tabs to reorder them without changing the active page. Drag a bookmark beside another or onto a folder's interior to reorder or move it, retaining the full saved source tree. External drag payloads cannot pose as internal moves. Cross-window and folder/overflow overlay drags still need implementation/qualification.

**Add from browser…** opens a native browser/profile/search picker for one existing bookmark. **From browser…** beside the home address uses the same picker. Chromium-family bookmark JSON, Firefox read-only SQLite and exported HTML are supported. No browser credentials are read or copied, and source files are not edited. Shortcut bulk browser import remains open.

Current checks:97 Python and25 Node cases plus actual browser session/context/UI and native picker/icon fixtures. See the [current audit](../docs/notes/linux-parity-audit.md#second-audit-historical-snapshot) for the complete remaining list. Existing package artifacts predate this source revision; the desktop preview uses current source and persistent ignored data.

The second audit also adds standard native external file/URL drops (Copy/Link, Linux-only file references), desktop file-type icons, and a pending native preset/emoji/text/color/custom-image chooser. Legacy numeric icon modes render without rewriting portable metadata; unsupported private-use glyphs remain saved. Independent per-WebContents zoom keeps shared sign-ins without shared page scale, and navigation reapplies the selected percentage. Current verification is 103 native/data tests, 26 Node cases, all 12 actual-engine lifecycle checks, expanded renderer/session/context checks, native picker screenshots, six native group-drag modes/hosts and a real native external file drop. Physical Ctrl+wheel remains unqualified and is omitted from the help sheet. Complete catalog, overlay, fullscreen, positioning and release gaps remain explicitly listed in [the parity audit](../docs/notes/linux-parity-audit.md).

The third parity pass implements nested draggable bookmark folder/overflow overlays above the isolated page, KDE device-local last-dragged positions through a scoped QtDBus bridge, a native opening-position grid, and contained/display page fullscreen with trusted exit/maximize controls and intrinsic video fitting. Actual private compositor pointer drag and titlebar move/reopen checks pass; fullscreen uses synthetic local media. Current source verification is107 native/data tests and29 Node cases plus real-engine regression drivers. QtDBus is now a runtime module requirement; Debian packaging declares `python3-pyside6.qtdbus`. The app loads its current KWin script at every start; the real preview reloads only its own temporary helper. Cross-window drags and broader catalogs, services and release gates remain open in [the audit](../docs/notes/linux-parity-audit.md).

## Current parity continuation

This pass supersedes corresponding open-gap claims in the historical tables below. Windows reference remains ItemEditorWindow, AppPickerRowActions, BookmarkPicker and IconGallery; native controls retain KDE painting.

| Finding | Implemented correction | Qualification / limits |
| --- | --- | --- |
| Shortcut icons ignored or could only be paths | Native pending preset/Unicode/emoji/color/custom-image choice, restored saved selection, decoded-image fallback and colored glyph rendering. Shortcut form saves only on acceptance and retains unknown metadata. | Native picker and failure checks pass. Full Fluent/selfh.st catalogs and cross-device custom shortcut image bytes remain open. Launcher custom-image bytes already use the portable sync boundary. |
| Missing browser bookmark bulk import | Checkable native browser/profile/folder tree, Select visible/Clear, checked selection retained through search, source-ordered append through one guarded full-document transaction. Firefox uses a bounded read-only SQLite snapshot; HTML retains folder ancestry. | Native selection/import and stale/read-only/hidden-source preservation pass. Browser files are read only; no passwords or cookies are imported. |
| Missing application row commands | All apps/Applications/Web apps filters and native mouse/keyboard Open/Open containing folder menus; right-click retains pending selection. | Actual private KDE pointer context action passes. Complete browser app-window/profile selection remains open. |
| Missing website icon choice | Explicit public `/favicon.ico` preview for launcher/item, no account cookies/auth reuse, redirects or third-party service; bounded time/bytes/dimensions and normalized PNG. Confirm alone writes the selected cache file. | Native success, oversized/timeout/cancel and reply lifetime checks pass. No signed-in page icon adoption or manifest discovery. |
| Linux delivery lacked updates | AppImage-only x64 builder, private runtime, native About update checks/download/install-restart and user login startup enabled by default. | Actual isolated AppImage startup, browser seccomp and file replacement/restart preserve local settings/cookie; native About fits 650/800/1000px. See [delivery details](#linux-appimage-delivery). No release is published. |

Current regression result:137 native/data tests and29 Node cases pass, with native shortcut/update UI drivers and the real AppImage runtime driver. Evidence lives under `.artifacts/linux-native/parity-audit/` and `.artifacts/linux-appimage/`. The private package test uses synthetic data, not personal accounts. Source preview retains its existing data and disables real startup setup.

Remaining work includes column-edge resizing and cross-window drags, full icon catalogs and custom shortcut image portability, complete browser/profile selection, additional sync/shared transports, extensions/saved-login/profile cleanup/full machine backup/animation settings, per-launcher taskbar identity, mixed-output/scale and physical Ctrl+wheel acceptance, full Windows build/native comparison (deferred), signed-in service workloads, ARM64 builds, bundled Qt KDE theme-plugin fidelity and additional baseline-desktop qualification. Earlier pass counts and package references below are historical.

## Latest preview feedback fixes

Blank-tab navigation now reclaims the temporary address-row space immediately. System presents tray positioning in a native card with plain-language status/actions. Auto Sync persistently explains missing prerequisites; older cloud files still require a Windows version with Linux sync support to upload, followed by download here. This is an intentional cross-platform data-preservation gate, not a connection failure.139 native/data tests and actual-engine UI checks pass. The earlier AppImage artifact predates these source-preview fixes.

## Local installed-app testing

Continue local testing by updating the existing AppImage at its current path and reopening its original data directory. Do not launch an extra source preview when an installed AppImage is the requested target. Keep a previous image for recovery, stop only identified app processes, and preserve installed settings, profiles and startup choice. Preview data is separate and must not silently overwrite installed data. System explanatory body text and extension availability now use native cards; About includes its version within the app card.

The latest local Settings build is now installed at the existing user AppImage path; actual mounted-runtime startup on Fedora KDE passes, with one instance and unchanged installed settings/sign-in/startup choice. This supplements the earlier isolated extract-and-run result; additional baseline-desktop qualification and packaged KDE theme fidelity remain open.

### KDE appearance in AppImage launches

`AppRun` now prefers a complete distro Python/Qt/KDE runtime when the KDE desktop has Python3.11+, PySide6 QtWidgets/QtNetwork/QtDBus with Qt6.8.2+ (below7), dbus-next and the native KDE platform plugin. `host_bootstrap.py --probe` checks those prerequisites without creating a window. Host Qt loads only its own plugins; the bundled Qt stack remains isolated and is used when prerequisites are absent. No host packages are installed or required for the bundled fallback. An internal `LITTLE_LAUNCHER_BUNDLED_RUNTIME=1` override qualifies that fallback. Fedora native probing selects Breeze and the user's dark palette; this fixes the observed installed AppImage regression on this machine, not native-style parity for all fallback-only desktops.

### Choosing website icons

Open the web launcher and wait for its page to load. In Launcher Settings, choose Icon → Choose icon → Website icon → Use website icon, then Confirm. The preview uses the icon declared by the actual loaded site, including its image CDN; Fetch website icon remains a public fallback and Custom image supports file selection. There is one chooser, with Composite offered only for shortcut launchers.141 native/data tests and actual-engine cross-origin icon checks cover pending saves, identity and source preservation. Full catalog parity remains tracked separately.

### Linux extensions and durable notifications

Settings → Browser extensions manages Bitwarden and unpacked extensions. Extension popups are also available in each web launcher’s More → Extensions menu. Code is app-wide; vault/settings data stays private to each local sign-in profile, or shared only when launchers use the shared profile. The app verifies the official Bitwarden package and shows requested permissions before enabling it. Notification choices now survive app updates; one new approval may be needed because earlier versions kept them only in memory. See [the Linux architecture](../docs/linux.md#linux-site-permissions-and-extensions) and [the current audit](../docs/notes/linux-parity-audit.md). Real vault/passkey and Google sign-in acceptance remain separate from the account-free extension fixture.

### Worker notification delivery and bounded qualification

Electron45.2.1 is now locked, including Chromium fixes and extension storage.sync support. Plain renderer notifications reach KDE, but Electron's persistent service-worker showNotification resolves without delivery. `worker_notifications.cjs` and the trusted local `notification_worker_preload.cjs` implement only the standard notification API: native worker/session identity, real scope origin, saved grant and a live owning launcher are required. Requests are bounded JSON, display/rate/count limits apply, and no launcher/settings/file APIs are exposed. `notification_frame.cjs` uses standard MessageChannel/service-worker messaging for page registration calls; ordinary page views retain no Node or app IPC preload. Existing worker scripts/registrations and account storage are never rewritten or unregistered. Native KDE notifications support worker click/data delivery, bounded waitUntil work and owning-window focus. Permission reset clears delivered records. These are compatibility shims, not a claim of complete Push/GCM support.

The isolated KDE test confirms native/page/worker delivery and an actual worker notificationclick event with its original data. Repeated app updates retain stored origin permissions. Notification content is never logged. Packaging includes the dynamically loaded libnotify library; the builder enforces the locked Electron version and caps its assembly container at2GiB RAM/3GiB RAM+swap, with one compression thread and256MiB compression budget. After a host OOM/reboot, retained evidence identified a10GiB esbuild victim in the Paseo service; this does not identify the originating build. Run heavyweight qualification sequentially.

Final installed qualification: the AppImage now uses locked Electron45.2.1, contains the generated extension compatibility runtime and libnotify, and is updated at the existing user path. Bitwarden’s verified package is installed in local user data. Actual packaged Bitwarden login UI, two-profile isolation/revocation, native KDE worker notification delivery and click-data routing pass;144 native and32 Node tests pass. The installed app retains its original launcher document, startup choice, OneDrive account state and KDE theme. Live WhatsApp message delivery, signed-in Teams/Bitwarden passkeys and Google account sign-in remain user acceptance. Google is not claimed fixed. No release was published.

### Bookmark strip alignment follow-up

The native Windows bookmark strip centers while its contents fit, then packs from the left with overflow. Linux trusted chrome now centers the fitting bookmark row and explicitly switches to left packing when overflow is needed. Fit calculations use natural button widths, actual padding/gap and the add/overflow controls rather than scrollWidth, which is unreliable for centered overflowing content. The actual-engine UI fixture measures a centered multi-bookmark row and retains icon-only/overflow behavior. The installed AppImage is the local update target; no separate source preview is launched.

Web-launcher headers include an Extensions list beside More. Use an extension's submenu to open it or select Pin to the header; right-click its pinned icon to unpin. These choices stay on this device, while each extension uses the launcher's existing sign-in profile. Bitwarden is user-confirmed working; Google sign-in is still rejected in the reported Messages flow and is not claimed fixed. Loaded bookmark favicons refresh from page declarations, including bounded CDN raster icons and native normalization for WebP.

Google compatibility trial: Only HTTPS accounts.google.com sign-in requests/pages use the exact bare `Chrome` UA requested by Ryan. The existing Chromium control channel restores the full Linux Chromium identity before leaving; Messages and YouTube themselves keep their normal identity. The broader override was tested and rejected because Messages returned HTTP400. Successful real Google sign-in remains pending user retry. YouTube favicon lookup now follows its observed non-www→www redirect, and failed first icon declarations fall back to later raster candidates. The Extensions button now uses a puzzle-piece symbol. These changes update the installed AppImage in place without resetting browser profiles.

All extension storage and sign-in/unlock behavior follows the browser profile: launchers using one profile share extension state; private profiles remain independent. No vendor-specific runtime behavior is added. Installation now offers generic ZIP/folder import rather than a dedicated vendor button. Existing managed packages and profile data stay in place. The generic two-launcher/two-process fixture verifies storage sharing, persistence and private-profile isolation; session state is expected to clear on full browser restart.

Icon selection now includes searchable selfh.st icons with cached thumbnails, attribution and native pending Confirm/Cancel selection. Chosen images sync as bytes; glyph/emoji previews preserve their appearance without requiring another platform's font. Older peers' missing file paths cannot erase an available local image. Whole-launcher sync requires writer marker2; full Windows UI qualification is still deferred.

## Whole-launcher and icon qualification follow-up

Current checks:150 native tests,35 browser-policy tests,8 production C# sync/model cases and40 reorder cases. A synthetic Python→C#→Python payload retains exact selfh.st image bytes, glyph-preview PNG bytes and whole-launcher OS ownership. Private KDE verifies the live selfh.st chooser and disabled foreign cards. Dynamic extension resources and inline form filling now pass with strict CSP after fixing Little Launcher's subframe redirect guard; dynamic-URL privacy stays enabled. Full WinUI compilation and signed-in service acceptance remain separate.

Shortcut edit mode now offers left/right icon-grid edge grips, transient live reflow and release-only guarded saves in both native hosts. On Wayland the flyout viewport stays stable during the gesture. The removed per-item OS menu's leftover background-context reference is fixed.152 native cases and real private pointer gestures cover this follow-up.

Windows compatibility compilation is now qualified by full x64 and ARM64 Release builds and signed 1.41.1.1 test packages/bundle. Files and public certificate are in host Downloads; native Windows/laptop rendering, sign-ins and live OneDrive upload acceptance are still separate from successful builds.

### Linux notification permission and activation correction

Electron's Boolean permission-check API reported unknown notification origins as denied. Sites that check before requesting permission therefore skipped their consent UI, unlike Windows. `browser/page_notifications.cjs` presents standard Notification/Permissions APIs with unknown = default/prompt, preserving saved allow/deny choices. A native, exact-profile/origin consent request persists through the unchanged permission store; shared-profile pages update live, while private profiles and other origins remain isolated. Reset returns that profile to default. No automatic grant or Windows permission change is introduced.

The page adapter uses document-start CDP evaluation and a bounded notification-only binding authenticated by native default execution-context identity, current origin and live owned WebContents. Its global binding is removed immediately; no Node, Electron preload, files, settings or general launcher commands reach ordinary pages. Only secure HTTP(S)/real loopback contexts are eligible. Saved host permission controls display regardless of page presentation. Rate, size, count and stale-document guards apply. New views first create an inert renderer before integration and ordinary navigation; that bootstrap does not become a saved tab or Back entry, and preparing pages cannot freeze/unload prematurely.

Native notification clicks select and restore the owning launcher/tab without reload-on-open or replacement generic windows. Worker `WindowClient.focus` and `clients.openWindow` compatibility is limited to a live native notification-click task, worker identity, session and granted origin. Focus stays same-origin; opening permits normal HTTP(S) links and respects external-link preference. Cross-origin opens return no client to the worker. Expired tasks and unsafe schemes cannot activate windows; ordinary background worker operations retain native behavior.

`dev/verify_notification_activation.cjs` exercises actual WebLauncher instances, hidden regular/preloaded flyout windows, native page click delivery, worker focus/open and no general page bridge. `dev/notification_test_bus.py` supplies only a synthetic notification service on a private nested bus; it must never replace the user's desktop service. `dev/verify_notification_permissions.cjs` verifies shared/private/origin isolation, live PermissionStatus, denial/reset, blocked unapproved display and a second full-process restart without repeated prompts. The earlier delivery fixture proved click data but missed window visibility and initial permission presentation; this correction supersedes that evidence. Current checks pass: 152 native tests, 43 Node tests, actual notification activation/permission drivers, session restoration, browser UI and strict-CSP dynamic extension resource regression. Real Google Messages, Teams and WhatsApp account/message acceptance remains a user retest; these checks do not establish complete Push/GCM support.

Installed notification follow-up: the rebuilt AppImage replaced the existing user path and relaunched one native KDE/Breeze instance. Mounted notification/profile/window/lifecycle sources and image digest match; exact settings, extension catalog and notification-permission hashes, OneDrive metadata and startup choice were retained. Evidence: `.artifacts/linux-native/notification-activation/installed-update.json`. Real service notification-click and prompt acceptance remains a user retest.


## Icon chooser layout parity follow-up

Windows Launcher Settings has no separate custom-image Browse button. Its custom-file row only identifies the current saved image; Browse for image remains inside the first chooser tab, using the existing image-selection commit path.

Linux `icon_picker.py` now follows the compact Windows gallery structure: a shared search field above the tabs, scrollable Launcher presets/App icons, Symbols, Emoji and selfh.st content, and a pinned native Confirm/Cancel footer with a small pending preview. Website choices and Browse for image are in the first tab instead of a separate website destination. Symbol color swatches precede the symbol grid; choosing another symbol retains the pending color, while Emoji keeps its native colors. Search covers local labels and selfh.st name/tag/category metadata. Qt owns the palette, tabs, corners and dialog-button ordering. The symbol catalog remains a native subset, not a claim of the complete Windows Fluent catalog or a bundled Windows font.

Saved Unicode choices restore to Symbols or Emoji. Controlled local selfh.st filenames restore their catalog selection and reveal it after layout; a saved match beyond the first120 reserves a visible slot without exceeding that bound. Custom Browse and page choices retain pending selection and Confirm-only writes. `dev/verify_icon_chooser_layout.py` qualifies actual KDE geometry, search, web-only choices, symbol color persistence, overflow and Cancel; the live selfh.st picker/portable-byte fixture and all152 native/data regressions pass. The settings opening-position combo also now shrinks within its existing200px preferred width so its adjacent Choose button cannot force a narrow form beyond the viewport.

The swatches paint bounded colored raster icons rather than changing text foreground roles, which Breeze can override. The real KDE driver checks each displayed button’s center pixel against its color. The current signed x64 Release was installed in the Windows VM: native UI Automation verified the396px search control, exactly one chooser-owned Browse action, Cancel returning to Settings, and no external Browse button. SignatureKind Developer and the executable inside its InstallLocation were verified. Windows capture through the RDP framebuffer was unavailable; acceptance here is native control/geometry verification, not a screenshot comparison.

Installed follow-up: the final color-swatch AppImage replaced the same user file and relaunched one native KDE/Breeze owner. Mounted sources/image digest and exact settings, permission and extension-catalog hashes were verified; OneDrive metadata and startup preference were retained. Evidence: `.artifacts/linux-native/icon-chooser-parity/installed-update.json`. The Windows change is installed in the test VM; this task did not refresh the earlier laptop Downloads package.


## Manual icon upload, cloud revisions and collapsed destinations

A real read-only inspection identified the reported Linux-to-Windows Side browser mismatch: the chosen Linux custom image had not reached OneDrive, whose icon remained a green globe. Both the stored revision and the complete launcher content had changed since the last successful sync. Existing manual Upload asked for replacement confirmation before checking that revision, then refused the upload. This was a blocked upload, not lost image bytes in the Windows renderer. No personal cloud data was uploaded during diagnosis.

Linux `LauncherSync.prepare_upload` now reads the current cloud copy first and prepares one native review; `SettingsWindow._review_upload` owns the confirmation. `confirm_upload` is bound to that snapshot, exact icon bytes, local revision, a five-minute single-use token and the observed cloud revision/content. Cancel preserves both sides. Changes during review or commit fail visibly. A confirmed replacement backs up the previous cloud document locally, then uses the existing conditional OneDrive upload session. Manual failures appear in a native warning, rather than only a low-page status line. Old-writer compatibility checks remain mandatory.

Sync compares complete portable document fingerprints with the last successful baseline. A revision-only re-upload of unchanged content is not a conflict: the newer local content can upload against the fresh revision. Identical copies simply refresh the baseline. When only the cloud content changed, manual Upload offers Download instead of replacing it with an older local copy; automatic sync already downloads when the local baseline is unchanged. When both complete documents changed differently, automatic sync pauses and the native review offers Upload this device, Download OneDrive or Cancel. Conflict detection is at the complete launcher-document level, not a per-field merge. A stale revision alone can no longer create a false conflict.

Windows `SyncPage` and Linux `Destination` start every destination collapsed. Enabled/account state stays visible in the header, independent of expansion; closing a card does not disable sync. Windows can still open an unconfigured destination after the user enables it.

Qualification:158 Linux native/data cases and9 production C# model/payload cases pass. Tests include an actually different web-icon raster surviving Windows materialization/in-place merge/return upload, revision-only updates, latest-cloud handling, changed/replayed review tokens, cancellation, backups, and local/cloud races. `linux/dev/verify_sync_review.py` verifies a real KDE native dialog with one confirmation per attempt and exact new icon bytes using an in-memory cloud. Live retry of the personal Side browser upload and subsequent Windows download remain user acceptance.


### Existing OneDrive file update correction

The later HTTP409 was a separate transport defect: `conflictBehavior=fail` rejects an existing filename even with the current revision. A live disposable app-folder fixture reproduced409 with fail, succeeded with replace, rejected a stale session-creation revision with412, and rejected the final range after a concurrent edit with404 while preserving the concurrent bytes. The fixture was deleted. This is current-service evidence, not a claim that every future provider race has been exhaustively qualified.

`OneDrive.upload` now resolves the reviewed app-folder file to its immutable item ID, verifies its current eTag, and creates the documented existing-item upload session using replace plus exact If-Match. Stale metadata fails before session creation. Preauthenticated range URLs receive no bearer token; failed sessions are cancelled and never retried as unconditional writes. See [Microsoft's upload-session contract](https://learn.microsoft.com/en-us/graph/api/driveitem-createuploadsession?view=graph-rest-1.0).

Ryan's already-approved real upload was retried only after verifying that both the local source/icon files and the backed-up reviewed cloud content were unchanged. Reading OneDrive back confirmed the exact selected Side browser custom-image bytes and the complete approved portable document. Evidence is `approved-upload-result.json` and `graph-existing-item-probe.json` under `.artifacts/linux-native/sync-startup-followup/`.160 native/data tests and9 production C# model/payload cases pass. The Windows laptop still needs its ordinary Download to receive the uploaded icon.

Current qualification: the real previously approved Side browser upload succeeded through the corrected transport, and exact selected icon bytes were read back from OneDrive. The final AppImage build passes160 native/data checks. Its last transport update is ready for installation during an approved Little Launcher restart window; existing installed sync review and collapsed-card behavior are already verified. Windows1.41.1.2 is installed and verified as Developer in the test VM, with five collapsed destinations and the prior startup-off state preserved despite the fresh-install default being on.

Final installed status: Ryan approved the current Little Launcher restart window. The final existing-item upload transport is installed at the same AppImage path; one native KDE instance, mounted sources/image digest and unchanged launcher settings, account/startup choices, notification permissions and extension catalog were verified. The approved successful upload baseline/revision bookkeeping was applied only after the prior process stopped, preserving other local preferences. Side browser’s exact selected image was already verified in OneDrive. Windows Download remains user acceptance. Evidence: `.artifacts/linux-native/sync-startup-followup/installed-update.json`.
