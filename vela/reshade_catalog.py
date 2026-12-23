"""ReShade add-on browser: search, categories and selectable tiles.

Opened above the ReShade installer, whose dialog owns the choice; every change is
reported through selection_changed. Nothing is downloaded here.
"""

from PySide6.QtCore import QEasingCurve, QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .animation import ButtonMotion, CardMotion
from .controls import NoWheelComboBox, SettingsScroll
from .icons import line_icon
from .layout_helpers import CategoryRail, modal_header
from .modal import FrostedModal
from .motion import Motion
from .reshade_packages import CATEGORIES, required_by, with_requirements
from .reshade_widgets import OptionTile, meta_label
from .theme import MODAL_STYLE, TOKENS

ALL = "All add-ons"
SELECTED = "Selected"
CARD_HEIGHT = 164
LINK_WIDTH = 72  # the source link beside the details


def size_text(size):
    return f"{size / 1e6:.1f} MB" if size >= 50_000 else "under 0.1 MB"


def count_text(count, noun):
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def totals_text(packages):
    effects = sum(len(package.effects) for package in packages)
    size = sum(package.size for package in packages)
    return f"{count_text(effects, 'effect')} · {size_text(size)}"


class AddonCard(OptionTile):
    """One package; the inherited checkbox is the state and the whole tile toggles."""

    def __init__(self, package):
        super().__init__(package.name, package.description)
        self.package = package
        self.checkbox.setToolTip(package.name)
        self.checkbox.setAccessibleName(package.label)
        self.checkbox.setStyleSheet("font-weight: 600;")
        layout = self.layout()
        author = meta_label(f"by {package.author}")
        layout.insertWidget(1, author)
        self.description.setToolTip(package.description)
        self.info = QLabel()
        self.info.setObjectName("fontMeta")
        self.info.setToolTip(
            "\n".join(package.effects[:40]) + ("\n…" * (len(package.effects) > 40))
        )
        self.source = QPushButton("GitHub")
        self.source.setIcon(line_icon("external", 14, TOKENS["LINK"]))
        self.source.setIconSize(QSize(14, 14))
        self.source.setLayoutDirection(Qt.RightToLeft)
        self.source.setObjectName("fontSource")
        self.source.setAccessibleName(f"{package.label} on GitHub")
        self.source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(package.source)))
        footer = QHBoxLayout()
        footer.addWidget(self.info, 1)
        footer.addWidget(self.source)
        layout.addLayout(footer)
        for label in (author, self.info):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.reveal = CardMotion(self)
        # The tile already paints its own hover; keep only the shared entrance.
        self.reveal.highlight.hide()
        ButtonMotion(self.source)
        self.details = ""

    def describe(self, needed_by, query):
        """Say what the search found inside, and why a tile is locked."""
        found = self.package.matching_effects(query) if query else []
        notes = []
        if found:
            notes.append("Includes " + ", ".join(found[:3]))
        if needed_by:
            notes.append("Needed by " + ", ".join(needed_by))
        self.details = " · ".join(notes) or totals_text([self.package])
        self.elide()

    def elide(self):
        room = max(0, self.width() - 32)
        self.info.setText(
            self.info.fontMetrics().elidedText(self.details, Qt.ElideRight, room - LINK_WIDTH)
        )
        # Three lines of description; its tooltip holds the full text.
        metrics = self.description.fontMetrics()
        words = self.package.description.split()
        text = " ".join(words)
        while (
            len(words) > 1
            and metrics.boundingRect(0, 0, room, 1000, Qt.TextWordWrap, text).height()
            > metrics.lineSpacing() * 3
        ):
            words.pop()
            text = " ".join(words) + "…"
        if text != self.description.text():
            self.description.setText(text)
        name = self.checkbox.fontMetrics().elidedText(
            self.package.name, Qt.ElideRight, max(0, room - 38)
        )
        if name != self.checkbox.text():
            self.checkbox.setText(name)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.elide()


class ReShadeCatalog(FrostedModal):
    selection_changed = Signal(object)
    closed = Signal()

    def __init__(self, owner, packages):
        super().__init__(owner)
        self.packages = packages
        self.chosen = set()
        self.category = ALL
        self.columns = 0
        self.visible_cards = []
        self.reveal_generation = 0
        # Ten categories must fit beside the grid at the smallest window size.
        self.setStyleSheet(
            MODAL_STYLE + "QPushButton#fontCategory { min-height: 28px; max-height: 28px; }"
        )
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(18)
        _, _, close = modal_header(layout, "ReShade add-ons", self.dismiss)
        body = QHBoxLayout()
        body.setSpacing(22)
        layout.addLayout(body, 1)
        body.addWidget(self.build_sidebar())
        right = QVBoxLayout()
        right.setSpacing(14)
        body.addLayout(right, 1)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search add-ons, authors or effects, such as SMAA…")
        self.search.setAccessibleName("Search ReShade add-ons")
        self.search.textChanged.connect(self.reset_results)
        tools.addWidget(self.search, 1)
        self.sort = NoWheelComboBox()
        self.sort.addItems(("ReShade order", "Name A–Z", "Most effects"))
        self.sort.setAccessibleName("Sort add-ons")
        self.sort.currentIndexChanged.connect(self.reset_results)
        tools.addWidget(self.sort)
        right.addLayout(tools)
        self.result = QLabel()
        self.result.setObjectName("fontMeta")
        right.addWidget(self.result)
        self.scroll = SettingsScroll()
        self.scroll.setObjectName("fontCatalogScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content = QFrame()
        self.content.setObjectName("fontCatalogContent")
        self.grid = QGridLayout(self.content)
        self.grid.setContentsMargins(0, 0, 8, 0)
        self.grid.setSpacing(14)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.empty = QLabel("No matching add-ons. Try another category or search.", self.content)
        self.empty.hide()
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidget(self.content)
        self.scroll.viewport().installEventFilter(self)
        right.addWidget(self.scroll, 1)
        footer = QHBoxLayout()
        self.summary = QLabel()
        self.summary.setObjectName("fontMeta")
        footer.addWidget(self.summary, 1)
        self.done = QPushButton("Done")
        self.done.setObjectName("apply")
        self.done.setMinimumWidth(120)
        self.done.clicked.connect(self.dismiss)
        footer.addWidget(self.done)
        right.addLayout(footer)
        self.cards = {}
        for key, package in packages.items():
            card = AddonCard(package)
            card.setParent(self.content)
            card.hide()
            card.checkbox.toggled.connect(lambda checked, key=key: self.toggle(key, checked))
            self.cards[key] = card
        self.button_motions = [
            ButtonMotion(button) for button in (close, self.done, *self.category_buttons.values())
        ]

    def build_sidebar(self):
        sidebar = CategoryRail(spacing=3)
        nav = sidebar.layout()
        group = QButtonGroup(self)
        self.category_buttons = {}
        for category in (ALL, *CATEGORIES, SELECTED):
            # A single ampersand would become a keyboard mnemonic.
            button = QPushButton(category.replace("&", "&&"))
            button.setObjectName("fontCategory")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, name=category: self.select_category(name))
            group.addButton(button)
            self.category_buttons[category] = button
            nav.addWidget(button)
        self.category_buttons[ALL].setChecked(True)
        nav.addStretch()
        self.nav_indicator = sidebar.indicator
        self.nav_motion = Motion(self)
        self.nav_motion.setDuration(340)
        self.nav_motion.setEasingCurve(QEasingCurve.OutCubic)
        self.nav_motion.valueChanged.connect(self.nav_indicator.setGeometry)
        return sidebar

    def move_indicator(self, animated=False):
        target = self.category_buttons[self.category].geometry()
        self.nav_motion.stop()
        if animated:
            self.nav_motion.setStartValue(self.nav_indicator.geometry())
            self.nav_motion.setEndValue(target)
            self.nav_motion.start()
        else:
            self.nav_indicator.setGeometry(target)

    def select_category(self, category, animated=True):
        self.category = category
        self.category_buttons[category].setChecked(True)
        self.move_indicator(animated)
        self.reset_results()

    def toggle(self, key, checked):
        if checked:
            self.chosen.add(key)
        else:
            self.chosen.discard(key)
        self.sync()
        self.selection_changed.emit(set(self.chosen))

    def sync(self):
        """Show the choice plus its requirements; a needed add-on stays locked on."""
        query = self.search.text().strip().casefold()
        effective = with_requirements(self.chosen, self.packages)
        for key, card in self.cards.items():
            needed_by = required_by(key, self.chosen, self.packages)
            card.checkbox.blockSignals(True)
            was_checked = card.checkbox.isChecked()
            card.checkbox.setChecked(key in effective)
            card.checkbox.blockSignals(False)
            card.set_locked(bool(needed_by))
            if was_checked != card.checkbox.isChecked():
                card.animate(card.selection_motion, "selected", key in effective)
            card.describe(needed_by, query)
        selected = [self.packages[key] for key in effective]
        self.summary.setText(
            f"{count_text(len(selected), 'add-on')} selected · {totals_text(selected)}"
            if selected
            else "Nothing selected · ReShade is installed without effects"
        )

    def matching(self):
        query = self.search.text().strip().casefold()
        effective = with_requirements(self.chosen, self.packages)
        found = [
            package
            for key, package in self.packages.items()
            if (
                self.category == ALL
                or self.category in package.categories
                or (self.category == SELECTED and key in effective)
            )
            and (
                query in f"{package.name} {package.author} {package.description}".casefold()
                or package.matching_effects(query)
            )
        ]
        if self.sort.currentIndex() == 1:
            found.sort(key=lambda package: package.name.casefold())
        elif self.sort.currentIndex() == 2:
            found.sort(key=lambda package: -len(package.effects))
        return found

    def reset_results(self, *_):
        self.sync()
        self.reflow()
        self.scroll.verticalScrollBar().setValue(0)
        self.reveal_cards()

    def reflow(self):
        while self.grid.count():
            self.grid.takeAt(0)
        found = self.matching()
        self.visible_cards = [self.cards[package.key] for package in found]
        shown = set(self.visible_cards)
        for card in self.cards.values():
            if card not in shown:
                card.hide()
        width = max(200, self.scroll.viewport().width() - 8)
        self.columns = max(1, (width + 14) // 240)
        card_width = (width - (self.columns - 1) * 14) // self.columns
        for index, card in enumerate(self.visible_cards):
            card.setFixedSize(card_width, CARD_HEIGHT)
            self.grid.addWidget(card, index // self.columns, index % self.columns)
            card.show()
        self.empty.setVisible(not found)
        if not found:
            self.grid.addWidget(self.empty, 0, 0)
        self.result.setText(f"{count_text(len(found), 'add-on')} · {self.category}")

    def reveal_cards(self):
        """Stagger on-screen tiles; a newer result cancels the pending ones."""
        self.reveal_generation += 1
        if not self.panel.isVisible() or self.closing:
            return
        generation = self.reveal_generation
        self.grid.activate()
        order = 0
        for card in self.visible_cards:
            if card.y() - self.scroll.verticalScrollBar().value() > self.scroll.viewport().height():
                card.reveal.settle()
                continue
            card.reveal.prepare()
            QTimer.singleShot(
                order * 40,
                lambda card=card: (
                    card.reveal.appear()
                    if generation == self.reveal_generation and not card.isHidden()
                    else None
                ),
            )
            order += 1

    def eventFilter(self, watched, event):
        if (
            hasattr(self, "cards")
            and watched is self.scroll.viewport()
            and event.type() == QEvent.Resize
        ):
            # Changing the grid inside its own resize would recurse.
            QTimer.singleShot(0, self.reflow)
        return super().eventFilter(watched, event)

    def fit_panel(self):
        super().fit_panel()
        if self.panel.layout():
            self.panel.layout().activate()
            self.move_indicator()

    def open(self, chosen=()):
        # The installer disables its siblings, including this hidden overlay.
        self.setEnabled(True)
        self.chosen = set(chosen)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.category = ALL
        self.category_buttons[ALL].setChecked(True)
        self.sync()
        self.panel.show()
        super().fit_panel()
        self.panel.layout().activate()
        self.reflow()
        self.scroll.verticalScrollBar().setValue(0)
        super().open()

    def finished(self):
        super().finished()
        if not self.closing:
            self.search.setFocus()

    def hideEvent(self, event):
        self.reveal_generation += 1
        self.nav_motion.stop()
        super().hideEvent(event)
        self.closed.emit()
