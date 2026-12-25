"""The apps on the "Our other apps" page: what a catalogue may contain and where copies of it live.

The catalogue is the apps-promo repository's public ``apps.json``, the one the Windows page reads
(PROMO-3). Validation follows its ``catalog.ts``. This module has no Qt dependency and makes no
request; ``promo_feed`` downloads and ``other_apps_page`` draws.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import i18n
from .storage import atomic_write

# Fixed for every shipped copy: the apps-promo README lists it under "Permanent URLs".
MANIFEST_URL = 'https://raw.githubusercontent.com/Dynamic-Solutions-Canada/apps-promo/main/Assets/PromotedApps/apps.json'
MANIFEST_NAME = 'apps.json'
MANIFEST_LIMIT = 1024 * 1024
ICON_LIMIT = 512 * 1024

# This app's stable catalogue id, so it never lists itself.
OWN_APP_ID = 'little-launcher'

_ICON_NAME = re.compile(r'[A-Za-z0-9_-]+\.png')
_PLATFORMS = ('Android', 'Windows', 'Web')
_STORE_HOST = 'apps.microsoft.com'

# The catalogue's own English button labels, which it leaves to each app to translate.
_KNOWN_LABELS = {
    'View in Store': 'linuxOtherApps.viewInStore',
    'Visit website': 'linuxOtherApps.visitWebsite',
    'Open': 'linuxOtherApps.open',
}


class CatalogError(ValueError):
    """The bytes are not a catalogue this version understands."""


@dataclass(frozen=True)
class PromotedApp:
    """One card: an app other than this one that has a page Linux can open."""
    app_id: str
    name: str
    blurb: str
    blurbs: dict
    icon: str
    url: str
    label: str

    def description(self) -> str:
        """The description in the interface language, or the English one."""
        return self.blurbs.get(i18n.CATALOGS[i18n.locale()], self.blurb)

    def button_text(self) -> str:
        """The button's label, translated when it is one of the catalogue's standard labels."""
        key = _KNOWN_LABELS.get(self.label)
        return i18n.t(key) if key else self.label


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_web_link(value) -> bool:
    """True for a plain https address: no other scheme, and no embedded sign-in."""
    if not _is_text(value) or any(character.isspace() or ord(character) < 32 for character in value):
        return False
    try:
        parts = urlsplit(value)
        return (parts.scheme == 'https' and bool(parts.hostname)
                and parts.username is None and parts.password is None)
    except ValueError:
        return False


def _valid_link(link) -> bool:
    return (isinstance(link, dict) and link.get('platform') in _PLATFORMS
            and is_web_link(link.get('url')) and _is_text(link.get('label')))


def _link_for_linux(entry: dict) -> tuple[str, str] | None:
    """Choose what a card opens here, as (address, English label), or None when nothing suits Linux.

    An app's own optional ``linux`` object wins, then its destination when that is a web address,
    then its website, which may work here, and last the web page of its Windows-only Store listing.
    ``ms-windows-store:`` means nothing on Linux.
    """
    linux = entry.get('linux')
    if isinstance(linux, dict) and is_web_link(linux.get('url')) and _is_text(linux.get('label')):
        return linux['url'], linux['label'].strip()
    addresses = [entry.get('destination')]
    for platform in ('Web', 'Windows'):
        addresses += [link['url'] for link in entry['links'] if link['platform'] == platform]
    chosen = next((address for address in addresses if is_web_link(address)), None)
    if chosen is None:
        return None
    return chosen, 'View in Store' if urlsplit(chosen).hostname == _STORE_HOST else 'Visit website'


def parse_catalog(raw: bytes) -> list[PromotedApp]:
    """Validate a whole manifest and return the cards to show, in the catalogue's order.

    Any malformed entry rejects the manifest, so a broken download never replaces a good copy. Two
    things are tolerated: unusable translations (English is used) and an unusable ``linux`` object
    (the next link is used). This app, and apps with nothing Linux can open, are left out.
    """
    if len(raw) > MANIFEST_LIMIT:
        raise CatalogError('The catalogue is too large.')
    try:
        document = json.loads(raw)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise CatalogError('The catalogue is not JSON.') from error
    entries = document.get('apps') if isinstance(document, dict) else None
    if not isinstance(entries, list) or not entries:
        raise CatalogError('The catalogue lists no apps.')

    apps, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or not all(_is_text(entry.get(key)) for key in ('appId', 'name', 'blurb', 'icon')):
            raise CatalogError('A catalogue entry is incomplete.')
        if entry['appId'] in seen or not _ICON_NAME.fullmatch(entry['icon']):
            raise CatalogError('A catalogue entry has a repeated id or an unsafe icon name.')
        links = entry.get('links')
        if not isinstance(links, list) or not links or not all(_valid_link(link) for link in links):
            raise CatalogError('A catalogue entry has an unusable link.')
        seen.add(entry['appId'])

        link = _link_for_linux(entry)
        if entry['appId'] == OWN_APP_ID or link is None:
            continue
        blurbs = entry.get('blurbs')
        translated = {key: value for key, value in blurbs.items() if _is_text(value)} if isinstance(blurbs, dict) else {}
        apps.append(PromotedApp(entry['appId'], entry['name'], entry['blurb'], translated, entry['icon'], *link))
    return apps


def bundled_directory() -> Path:
    """The catalogue shipped with this version: beside the package in the AppImage, else the submodule."""
    package_root = Path(__file__).resolve().parents[1]
    bundled = package_root / 'promoted-apps'
    if bundled.is_dir():
        return bundled
    return package_root.parent / 'external' / 'promo' / 'Assets' / 'PromotedApps'


class CatalogCopy:
    """A manifest and its icons in one folder, read as a unit."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def manifest(self) -> bytes | None:
        """The stored manifest, or None when there is none or it cannot be read."""
        path = self.directory / MANIFEST_NAME
        try:
            return path.read_bytes() if path.stat().st_size <= MANIFEST_LIMIT else None
        except OSError:
            return None

    def apps(self) -> list[PromotedApp] | None:
        """The stored cards, or None when this copy is missing or damaged."""
        raw = self.manifest()
        try:
            return parse_catalog(raw) if raw is not None else None
        except CatalogError:
            return None

    def icon(self, name: str) -> Path:
        """Where the icon of that validated file name is kept."""
        return self.directory / name

    def save(self, manifest: bytes, icons: dict[str, bytes]) -> None:
        """Store a download. The manifest goes last, so an interrupted save keeps the old list."""
        for name, raw in icons.items():
            atomic_write(self.icon(name), raw)
        atomic_write(self.directory / MANIFEST_NAME, manifest)
