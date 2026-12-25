"""How buttons, fields, lists and menus look: like the Windows version, in the desktop's own colours (UI-16).

They stand out by their fill. The light theme adds Windows' very faint edge, and the dark one none. Text fields keep a line along their bottom, what floats
keeps a thin line around it, and whatever has the keyboard focus gets an accent line. Cards, rows and
switches paint themselves with the same `SurfaceColors`.
"""
from pathlib import Path

from PySide6.QtCore import QObject

from .launcher_card import SurfaceColors, mix
from .symbols import refresh_symbols

CONTROLS = Path(__file__).resolve().parents[1] / 'resources' / 'controls'


class AppStyle(QObject):
    """Applies the sheet to the application, and again whenever the desktop's colours change."""

    def __init__(self, application):
        super().__init__(application)
        self.application = application
        # One base style, or the parts the sheet leaves alone would differ between desktops.
        application.setStyle('Fusion')
        application.paletteChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        """Build the sheet from the current palette. Applying it is slow, so an unchanged one is skipped."""
        sheet = style_sheet(SurfaceColors(self.application.palette()))
        if sheet != self.application.styleSheet():
            self.application.setStyleSheet(sheet)
            refresh_symbols()


def style_sheet(colors: SurfaceColors) -> str:
    """The whole sheet for these colours."""
    names = ('window', 'text', 'card', 'hover', 'line', 'accent', 'on_accent', 'secondary', 'disabled',
             'control', 'control_hover', 'control_pressed', 'field')
    values = {name: getattr(colors, name).name() for name in names}
    values['edge'] = f'rgba(0, 0, 0, {colors.edge.alpha()})' if colors.edge else 'transparent'
    values['accent_hover'] = mix(colors.accent, colors.window, .12).name()
    values['selected_focus'] = mix(colors.card, colors.accent, .35).name()
    values['controls'] = CONTROLS.as_posix()
    values['theme'] = 'dark' if colors.dark else 'light'
    values['mark'] = 'light' if colors.on_accent.lightnessF() > .5 else 'dark'
    return _SHEET.format(**values)


_SHEET = """
QPushButton, QToolButton {{ background: {control}; color: {text}; border: 1px solid {edge}; border-radius: 4px;
    outline: none; }}
QPushButton {{ padding: 5px 11px; min-height: 20px; }}
QToolButton {{ padding: 4px; }}
QPushButton:hover, QToolButton:hover {{ background: {control_hover}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {control_pressed}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {disabled}; }}
QToolButton[autoRaise="true"] {{ background: transparent; border-color: transparent; }}
QToolButton[autoRaise="true"]:hover {{ background: {control_hover}; }}
QToolButton[autoRaise="true"]:pressed {{ background: {control_pressed}; }}
QPushButton:checked, QToolButton:checked {{ background: {control_hover}; border: 2px solid {accent}; }}
QPushButton:checked {{ padding: 4px 10px; }}
QToolButton:checked {{ padding: 3px; }}
QPushButton:default {{ background: {accent}; color: {on_accent}; border-color: {accent}; }}
QPushButton:default:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton:default:disabled {{ background: {line}; color: {disabled}; border-color: {line}; }}
QPushButton:focus {{ border: 2px solid {accent}; padding: 4px 10px; }}
QPushButton:default:focus {{ border-color: {text}; }}
QToolButton:focus {{ border: 2px solid {accent}; padding: 3px; }}
QPushButton::menu-indicator {{ image: url("{controls}/chevron-down-{theme}.svg"); width: 12px; height: 12px;
    subcontrol-origin: padding; subcontrol-position: center right; right: 9px; }}
QPushButton[opensMenu="true"] {{ padding-right: 30px; }}
QToolButton::menu-indicator {{ image: none; }}
QDialogButtonBox {{ dialogbuttonbox-buttons-have-icons: 0; }}

QLineEdit, QSpinBox, QComboBox {{ color: {text}; border: 1px solid {edge}; border-radius: 4px; padding: 5px 8px;
    min-height: 20px; selection-background-color: {accent}; selection-color: {on_accent}; }}
QLineEdit, QSpinBox {{ background: {field}; border-bottom: 1px solid {secondary}; }}
QLineEdit:focus, QSpinBox:focus {{ border-bottom: 2px solid {accent}; padding-bottom: 4px; }}
QLineEdit:disabled, QSpinBox:disabled {{ color: {disabled}; background: {card}; border-bottom-color: {line}; }}
QSpinBox {{ padding-right: 24px; }}
QSpinBox::up-button, QSpinBox::down-button {{ background: transparent; border: none; width: 22px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {control_hover}; }}
QSpinBox::up-arrow {{ image: url("{controls}/chevron-up-{theme}.svg"); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url("{controls}/chevron-down-{theme}.svg"); width: 10px; height: 10px; }}
QComboBox {{ background: {control}; combobox-popup: 0; }}
QComboBox:hover {{ background: {control_hover}; }}
QComboBox:focus {{ border: 2px solid {accent}; padding: 4px 7px; }}
QComboBox:disabled {{ color: {disabled}; background: {card}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{controls}/chevron-down-{theme}.svg"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {card}; color: {text}; border: 1px solid {line}; outline: none;
    selection-background-color: {control_hover}; selection-color: {text}; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 0 8px; color: {text}; }}
QComboBox QAbstractItemView::item:selected {{ background: {control_hover}; }}

QCheckBox {{ color: {text}; spacing: 8px; outline: none; }}
QCheckBox:focus {{ text-decoration: underline; }}
QCheckBox:disabled {{ color: {disabled}; }}
QCheckBox::indicator, QTreeView::indicator {{ width: 16px; height: 16px; border: 1px solid {secondary}; border-radius: 4px;
    background: {field}; }}
QCheckBox::indicator:focus, QCheckBox::indicator:hover, QTreeView::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked, QTreeView::indicator:checked {{ background: {accent}; border-color: {accent};
    image: url("{controls}/check-{mark}.svg"); }}
QCheckBox::indicator:indeterminate, QTreeView::indicator:indeterminate {{ background: {accent}; border-color: {accent};
    image: url("{controls}/dash-{mark}.svg"); }}

QListWidget, QTreeWidget {{ background: transparent; color: {text}; border: none; outline: none; }}
QListWidget::item {{ padding: 4px; border-radius: 4px; }}
QTreeWidget {{ show-decoration-selected: 0; }}
QTreeWidget::branch {{ background: transparent; }}
QTreeWidget::branch:closed:has-children {{ image: url("{controls}/chevron-right-{theme}.svg"); }}
QTreeWidget::branch:open:has-children {{ image: url("{controls}/chevron-down-{theme}.svg"); }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {hover}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {control_hover}; color: {text}; }}
QListWidget::item:selected:focus, QTreeWidget::item:selected:focus {{ background: {selected_focus}; }}
QHeaderView, QHeaderView::section {{ background: transparent; color: {secondary}; border: none; }}
QHeaderView::section {{ padding: 5px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {secondary}; border: 2px solid transparent; border-radius: 4px;
    padding: 6px 10px; margin-right: 2px; }}
QTabBar::tab:hover {{ background: {hover}; }}
QTabBar::tab:selected {{ color: {text}; border-bottom-color: {accent}; border-bottom-left-radius: 0;
    border-bottom-right-radius: 0; }}
QTabBar::tab:selected:focus {{ border-color: {accent}; }}

QMenu {{ background: {card}; color: {text}; border: 1px solid {line}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 10px; border-radius: 4px; }}
QMenu::item:selected {{ background: {control_hover}; }}
QMenu::item:disabled {{ color: {disabled}; background: transparent; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::separator {{ background: {line}; height: 1px; margin: 4px 6px; }}
QToolTip {{ background: {card}; color: {text}; border: 1px solid {line}; padding: 4px; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: {disabled}; border-radius: 3px; margin: 3px; }}
QScrollBar::handle:vertical {{ min-height: 28px; }}
QScrollBar::handle:horizontal {{ min-width: 28px; }}
QScrollBar::handle:hover {{ background: {secondary}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none;
    width: 0; height: 0; }}
QProgressBar {{ background: {line}; color: {text}; border: none; border-radius: 4px; text-align: center; min-height: 18px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
"""
