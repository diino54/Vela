"""The preview scene must never show on the desktop before Vela embeds it.

Opens only an owned Preview widget for about six seconds and watches the X11
root for a mapped top-level scene window. Needs a graphical X11/XWayland session.
Usage: python3 -B tests/check_preview_startup.py
"""

import ctypes as C
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "xcb"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from vela.preview import Preview, XWindows

VIEWABLE = 2


class Attributes(C.Structure):
    _fields_ = [
        *((name, C.c_int) for name in ("x", "y", "width", "height", "border", "depth")),
        ("visual", C.c_void_p),
        ("root", C.c_ulong),
        *((name, C.c_int) for name in ("class_", "bit_gravity", "win_gravity", "backing_store")),
        ("backing_planes", C.c_ulong),
        ("backing_pixel", C.c_ulong),
        ("save_under", C.c_int),
        ("colormap", C.c_ulong),
        ("map_installed", C.c_int),
        ("map_state", C.c_int),
        *((name, C.c_long) for name in ("all_events", "your_events", "do_not_propagate")),
        ("override_redirect", C.c_int),
        ("screen", C.c_void_p),
    ]


def watch(stop, scans, sightings):
    connection = XWindows()
    lib, display = connection.lib, connection.display
    lib.XGetWindowAttributes.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(Attributes)]
    root = lib.XDefaultRootWindow(display)
    while not stop.is_set():
        root_out, parent, count = C.c_ulong(), C.c_ulong(), C.c_uint()
        children = C.POINTER(C.c_ulong)()
        lib.XQueryTree(
            display, root, C.byref(root_out), C.byref(parent), C.byref(children), C.byref(count)
        )
        for index in range(count.value):
            title = connection.property(children[index], "_NET_WM_NAME").decode(errors="replace")
            attributes = Attributes()
            if (
                title.startswith("Vela Preview")
                and lib.XGetWindowAttributes(display, children[index], C.byref(attributes))
                and attributes.map_state == VIEWABLE
            ):
                sightings.append(time.monotonic())
        if children:
            lib.XFree(children)
        scans.append(1)
        time.sleep(0.004)
    connection.close()


def main():
    with tempfile.TemporaryDirectory() as directory:
        os.environ["XDG_CONFIG_HOME"] = directory
        app = QApplication([])
        window = QWidget()
        window.setWindowTitle("Vela owned startup test")
        window.resize(700, 480)
        preview = Preview(window)
        QVBoxLayout(window).addWidget(preview)
        window.show()
        stop, scans, sightings = threading.Event(), [], []
        watcher = threading.Thread(target=watch, args=(stop, scans, sightings))
        watcher.start()
        state = {}

        def finish():
            # Measure before quit(): it closes the windows and changes sizes.
            state["embedded"] = bool(preview.pid and preview.container)
            if state["embedded"]:
                state["sizes"] = preview.foreign.size(), preview.container.size()
            app.quit()

        QTimer.singleShot(6000, finish)
        try:
            app.exec()
        finally:
            stop.set()
            watcher.join()
            preview.shutdown()
    assert len(scans) > 100, "The desktop was not watched"
    assert state.get("embedded"), "The scene was not embedded"
    assert state["sizes"][0] == state["sizes"][1], state["sizes"]
    assert not sightings, f"Scene shown on the desktop for {sightings[-1] - sightings[0]:.2f} s"
    print("PASS: preview scene embedded without appearing on the desktop")


if __name__ == "__main__":
    main()
