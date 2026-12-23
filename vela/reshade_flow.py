"""Stable ReShade page IDs and page-specific layout limits."""

from enum import IntEnum


class Page(IntEnum):
    GAME = 0
    EFFECTS = 1
    REVIEW = 2
    INSTALL = 3
    READY = 4
    HOME = 5
    CONFIGURE = 6


def panel_size(page, mode, removed=False):
    """One width keeps the panel steady; only the height follows the task."""
    if page == Page.HOME:
        return 720, 318
    if page == Page.READY:
        return 720, 200 if removed else 504
    if page == Page.CONFIGURE:
        return 720, 600
    if page == Page.GAME and mode == "configure":
        return 720, 400
    return 720, 600
