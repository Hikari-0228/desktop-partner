"""面板的外觀。QSS 是 Qt 的樣式語法，寫法很像網頁的 CSS。"""

from .paths import ASSETS

LIGHT = {"bg": "#f4f6f5", "room": "#e8edeb", "card": "#ffffff", "ink": "#1d2b28", "soft": "#5c6d68", "line": "#d5ddda", "main": "#2f6f63", "on": "#ffffff", "warm": "#b8492c"}
DARK = {"bg": "#18211f", "room": "#121a18", "card": "#22302c", "ink": "#e8efec", "soft": "#a2b3ae", "line": "#3a4b46", "main": "#7cc4b4", "on": "#10201c", "warm": "#f0a48b"}

# {{ }} 是為了在 format 之後留下真正的大括號
QSS = """
QWidget {{ font-family: "Microsoft JhengHei UI"; font-size: 14px; color: {ink}; }}
Panel, QScrollArea, QScrollArea > QWidget > QWidget, QDialog {{ background: {bg}; }}
QTabWidget::pane {{ border: 0; border-top: 1px solid {line}; background: {bg}; }}
QTabBar::tab {{ padding: 9px 8px; color: {soft}; background: {bg}; border-bottom: 3px solid transparent; }}
QTabBar::tab:selected {{ color: {ink}; border-bottom-color: {main}; font-weight: bold; }}
QPushButton {{ background: {main}; color: {on}; border: 1px solid {main}; border-radius: 7px; padding: 6px 12px; }}
QPushButton:default {{ background: {main}; color: {on}; }}
QPushButton:hover {{ border-color: {ink}; }}
QPushButton:focus {{ border: 1px solid {ink}; }}
QPushButton:disabled {{ background: {line}; color: {soft}; border-color: {line}; }}
QPushButton[plain="true"] {{ background: transparent; color: {main}; border-color: transparent; padding: 6px 8px; }}
QPushButton[plain="true"]:hover, QPushButton[plain="true"]:focus {{ border-color: {line}; }}
QPushButton#drop {{ background: {card}; color: {ink}; border: 2px dashed {line}; padding: 26px 10px; }}
QPushButton#drop:hover {{ border-color: {main}; }}
QLineEdit, QPlainTextEdit, QComboBox, QDateTimeEdit, QTimeEdit, QDoubleSpinBox {{
  background: {card}; border: 1px solid {line}; border-radius: 7px; padding: 5px 8px; selection-background-color: {main}; selection-color: {on}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QTimeEdit:focus, QDoubleSpinBox:focus {{ border-color: {main}; }}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled, QDateTimeEdit:disabled {{ color: {soft}; background: {bg}; }}
QComboBox QAbstractItemView, QMenu {{ background: {card}; color: {ink}; selection-background-color: {main}; selection-color: {on}; }}
QComboBox::drop-down, QDateTimeEdit::drop-down {{ border: 0; width: 22px; }}
QComboBox::down-arrow, QDateTimeEdit[calendarPopup="true"]::down-arrow {{ image: url("{assets}/down.svg"); width: 12px; }}
QTimeEdit::up-button, QTimeEdit::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: 0; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {line}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {main}; }}
QSlider::handle:horizontal {{ width: 16px; margin: -6px 0; border-radius: 8px; background: {main}; }}
QFrame#row {{ border: 0; border-bottom: 1px solid {line}; }}
QLabel#heading {{ font-size: 16px; font-weight: bold; padding: 10px 0 2px; }}
QLabel#hint {{ color: {soft}; padding: 10px 2px; }}
QLabel#done {{ color: {soft}; text-decoration: line-through; }}
QLabel#late {{ color: {warm}; }}
QLabel#clock {{ font-size: 26px; min-width: 100px; }}
QLabel#user, QLabel#assistant {{ border-radius: 10px; padding: 8px 12px; }}
QLabel#user {{ background: {main}; color: {on}; margin: 5px 0 5px 60px; }}
QLabel#assistant {{ background: {card}; border: 1px solid {line}; margin: 5px 60px 5px 0; }}
QLabel#her, QLabel#me {{ border-radius: 14px; padding: 8px 13px; }}
QLabel#her {{ background: {card}; border: 1px solid {line}; }}
QLabel#me {{ background: {main}; color: {on}; border: 1px solid {main}; }}
QLabel#scene {{ color: {soft}; font-size: 12px; padding: 6px 0; }}
QLabel#small {{ color: {soft}; font-size: 12px; }}
QLabel#good {{ color: {main}; }}
ChatRoom, ChatRoom > QWidget > QWidget, QWidget#room {{ background: {room}; }}
QWidget#room {{ border-top: 1px solid {line}; }}
QPushButton#lock {{ background: {card}; color: {main}; border: 1px solid {line}; padding: 3px 10px; }}
QPushButton#lock:checked {{ background: {main}; color: {on}; border-color: {main}; }}
QPushButton#choice {{ background: {card}; color: {ink}; border: 1.5px solid {main}; border-radius: 9px; padding: 9px 12px; }}
QPushButton#choice:hover, QPushButton#choice:focus {{ background: {bg}; border: 2px solid {main}; }}
QLabel#toast {{ background: {ink}; color: {bg}; border-radius: 9px; padding: 10px 14px; }}
QFrame#alert {{ background: {card}; border: 3px solid #f2b134; border-radius: 18px; }}
QLabel#alertTitle {{ font-size: 26px; font-weight: bold; }}
QLabel#alertBody {{ font-size: 18px; }}
QCalendarWidget QWidget {{ alternate-background-color: {bg}; background: {card}; }}
QCalendarWidget QToolButton {{ color: {ink}; background: transparent; padding: 5px 8px; }}
QToolButton#qt_calendar_prevmonth {{ qproperty-icon: url("{assets}/left.svg"); }}
QToolButton#qt_calendar_nextmonth {{ qproperty-icon: url("{assets}/right.svg"); }}
QCalendarWidget QAbstractItemView {{ outline: 0; selection-background-color: {main}; selection-color: {on}; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {soft}; }}
"""


def stylesheet(dark: bool) -> str:
    return QSS.format(assets=ASSETS.as_posix(), **(DARK if dark else LIGHT))
