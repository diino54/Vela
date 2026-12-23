"""Look for running games without holding up the window.

A scan reads the memory map of every program the user runs, which takes long
enough to drop animation frames. Only the result reaches the Qt thread.
"""

from PySide6.QtCore import QThread, Signal

from . import mangohud


class SessionScan(QThread):
    found = Signal(object)

    def run(self):
        self.found.emit(mangohud.discover())
