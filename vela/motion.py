"""Animations that follow the desktop's reduced-motion setting.

Both classes read the setting whenever they start, so a change applies at once.
Reduced animations still run for one millisecond: `finished` stays asynchronous
and every state that waits for it ends the same way.
"""

from PySide6.QtCore import QAbstractAnimation, QPropertyAnimation, Qt, QVariantAnimation
from PySide6.QtGui import QGuiApplication


def reduced():
    """Whether the desktop asks for less motion; older Qt versions cannot tell."""
    hints = QGuiApplication.styleHints()
    accessibility = getattr(hints, "accessibility", None)
    preference = getattr(accessibility(), "motionPreference", None) if accessibility else None
    return preference is not None and preference() == Qt.MotionPreference.ReducedMotion


class _Reducible:
    wanted = 250  # Qt's own default

    def setDuration(self, duration):
        self.wanted = duration
        super().setDuration(duration)

    def start(self, policy=QAbstractAnimation.KeepWhenStopped):
        if not reduced():
            super().setDuration(self.wanted)
        elif self.loopCount() < 0:
            # An endless pulse shows its brightest moment and stays there.
            peak = self.keyValueAt(0.5)
            self.valueChanged.emit(self.endValue() if peak is None else peak)
            return
        else:
            super().setDuration(1)
        super().start(policy)


class Motion(_Reducible, QVariantAnimation):
    pass


class PropertyMotion(_Reducible, QPropertyAnimation):
    pass
