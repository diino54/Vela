"""Key-combination capture for MangoHud keybind options.

MangoHud matches keybinds against X keysyms, so the captured value is a
"+"-joined list of keysym names (for example ``Shift_L+F8``). The button only
holds the value; the window owns loading, dirty state and saving.
"""

import ctypes
import ctypes.util

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QPushButton

MODIFIERS = {
    "Shift_L": "Left Shift",
    "Shift_R": "Right Shift",
    "Control_L": "Left Ctrl",
    "Control_R": "Right Ctrl",
    "Alt_L": "Left Alt",
    "Alt_R": "Right Alt",
    "Super_L": "Left Super",
    "Super_R": "Right Super",
    "Meta_L": "Left Meta",
    "Meta_R": "Right Meta",
    "ISO_Level3_Shift": "AltGr",
}
# Used when the platform reports no native keysym (offscreen, some backends).
QT_MODIFIERS = {
    Qt.Key_Shift: "Shift_L",
    Qt.Key_Control: "Control_L",
    Qt.Key_Alt: "Alt_L",
    Qt.Key_Meta: "Super_L",
    Qt.Key_AltGr: "ISO_Level3_Shift",
}
QT_NAMES = {
    Qt.Key_Return: "Return",
    Qt.Key_Enter: "KP_Enter",
    Qt.Key_Space: "space",
    Qt.Key_Tab: "Tab",
    Qt.Key_Backspace: "BackSpace",
    Qt.Key_Delete: "Delete",
    Qt.Key_Insert: "Insert",
    Qt.Key_Home: "Home",
    Qt.Key_End: "End",
    Qt.Key_PageUp: "Prior",
    Qt.Key_PageDown: "Next",
    Qt.Key_Left: "Left",
    Qt.Key_Right: "Right",
    Qt.Key_Up: "Up",
    Qt.Key_Down: "Down",
    Qt.Key_Print: "Print",
    Qt.Key_Pause: "Pause",
    Qt.Key_ScrollLock: "Scroll_Lock",
}
_xkb = None


def keysym_name(keysym):
    """Name a keysym with libxkbcommon (already loaded by Qt); None if unknown."""
    global _xkb
    if not keysym:
        return None
    if _xkb is None:
        try:
            _xkb = ctypes.CDLL(ctypes.util.find_library("xkbcommon") or "libxkbcommon.so.0")
            _xkb.xkb_keysym_get_name.argtypes = (ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t)
        except (OSError, AttributeError):
            _xkb = False
    if not _xkb:
        return None
    buffer = ctypes.create_string_buffer(64)
    if _xkb.xkb_keysym_get_name(keysym, buffer, len(buffer)) <= 0:
        return None
    name = buffer.value.decode("ascii", "replace")
    return name if name.replace("_", "").isalnum() else None


def event_key_name(event):
    """Keysym name of a key event, from the native keysym or a Qt fallback."""
    name = keysym_name(event.nativeVirtualKey())
    if name:
        # Shift turns "a" into "A"; MangoHud maps either to the same key.
        return name.lower() if len(name) == 1 else name
    key = event.key()
    if key in QT_MODIFIERS:
        return QT_MODIFIERS[key]
    if key in QT_NAMES:
        return QT_NAMES[key]
    if Qt.Key_F1 <= key <= Qt.Key_F35:
        return f"F{key - Qt.Key_F1 + 1}"
    if Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        return QKeySequence(key).toString().lower()
    return None


def display_name(keys):
    def label(name):
        if name in MODIFIERS:
            return MODIFIERS[name]
        return name.upper() if len(name) == 1 else name.replace("_", " ")

    return " + ".join(label(name) for name in keys.split("+"))


class ShortcutButton(QPushButton):
    """Click, then press a combination: modifiers held, then one other key.

    Escape (alone) or leaving the button cancels and keeps the old value.
    """

    changed = Signal(str)  # a new combination was pressed
    updated = Signal()  # the value is another one, also after loading

    def __init__(self, keys, parent=None):
        super().__init__(parent)
        self.keys = keys
        self.held = []
        self.recording = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.clicked.connect(self.start)
        self.refresh()

    def set_keys(self, keys):
        self.keys = keys
        self.stop()
        self.updated.emit()

    def refresh(self):
        self.setText("Press keys…  Esc cancels" if self.recording else display_name(self.keys))
        self.setAccessibleName(f"Shortcut: {display_name(self.keys)}")

    def start(self):
        self.recording = True
        self.held = []
        self.setFocus(Qt.OtherFocusReason)
        self.grabKeyboard()
        self.refresh()

    def stop(self):
        if self.recording:
            self.releaseKeyboard()
        self.recording = False
        self.held = []
        self.refresh()

    def keyPressEvent(self, event):
        if not self.recording:
            super().keyPressEvent(event)
            return
        event.accept()
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key_Escape and not self.held:
            self.stop()
            return
        name = event_key_name(event)
        if not name:
            return
        if name in MODIFIERS:
            if name not in self.held and len(self.held) < 3:
                self.held.append(name)
            return
        keys = "+".join([*self.held, name])
        self.stop()
        if keys != self.keys:
            self.keys = keys
            self.refresh()
            self.changed.emit(keys)
            self.updated.emit()

    def keyReleaseEvent(self, event):
        if not self.recording:
            super().keyReleaseEvent(event)
            return
        event.accept()
        name = event_key_name(event)
        if name in self.held and not event.isAutoRepeat():
            self.held.remove(name)

    def focusOutEvent(self, event):
        self.stop()
        super().focusOutEvent(event)
