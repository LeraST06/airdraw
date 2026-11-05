"""Toolbar logic: buttons, layout, hit-testing, dwell selection, and tool state.

No drawing here (that's in overlay.py) and no canvas calls: the toolbar returns
`ToolbarEvent`s and the app decides what to do with them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from airdraw.ui.dwell import DwellSelector

Color = tuple[int, int, int]
Point = tuple[int, int]
Rect = tuple[int, int, int, int]  # x0, y0, x1, y1 (inclusive)


class Action(Enum):
    COLOR = "color"    # value: palette index
    SIZE = "size"      # value: brush size index
    ERASER = "eraser"  # toggle eraser tool
    UNDO = "undo"
    CLEAR = "clear"
    SAVE = "save"


@dataclass(frozen=True)
class Button:
    action: Action
    value: int = 0
    rect: Rect = (0, 0, 0, 0)

    @property
    def key(self) -> tuple[Action, int]:
        return self.action, self.value

    def contains(self, point: Point) -> bool:
        x0, y0, x1, y1 = self.rect
        return x0 <= point[0] <= x1 and y0 <= point[1] <= y1

    @property
    def center(self) -> Point:
        x0, y0, x1, y1 = self.rect
        return (x0 + x1) // 2, (y0 + y1) // 2


@dataclass(frozen=True)
class ToolbarEvent:
    action: Action
    value: int = 0


class Toolbar:
    """A row of buttons across the top: colors | sizes | eraser | undo, clear, save.

    Call `update(cursor, active, now)` every frame. It returns a ToolbarEvent when a
    button is selected by dwelling on it. Selection state for color, size and eraser
    is kept here (it's what the buttons highlight); the app reads `color`,
    `brush_thickness` and `eraser`.
    """

    def __init__(
        self,
        colors: list[Color],
        brush_sizes: tuple[int, ...] | list[int] = (4, 8, 16),
        width: int = 1280,
        button_size: int = 56,
        gap: int = 10,
        group_gap: int = 26,
        margin: int = 12,
        dwell_time: float = 0.6,
        dwell_grace: float = 0.15,
        selected_color: int = 0,
        selected_size: int = 1,
    ) -> None:
        if not colors:
            raise ValueError("toolbar needs at least one color")
        if not brush_sizes:
            raise ValueError("toolbar needs at least one brush size")
        self.colors = list(colors)
        self.brush_sizes = tuple(brush_sizes)
        self.margin = margin
        self.selected = min(max(selected_color, 0), len(self.colors) - 1)
        self.size_index = min(max(selected_size, 0), len(self.brush_sizes) - 1)
        self.eraser = False
        self.dwell = DwellSelector(dwell_time, dwell_grace)
        self.buttons = self._layout(width, button_size, gap, group_gap, margin)

    # --- layout ------------------------------------------------------------
    def _layout(self, width: int, size: int, gap: int, group_gap: int, margin: int) -> list[Button]:
        groups: list[list[tuple[Action, int]]] = [
            [(Action.COLOR, i) for i in range(len(self.colors))],
            [(Action.SIZE, i) for i in range(len(self.brush_sizes))],
            [(Action.ERASER, 0)],
            [(Action.UNDO, 0), (Action.CLEAR, 0), (Action.SAVE, 0)],
        ]
        n = sum(len(g) for g in groups)
        fixed = 2 * margin + (n - len(groups)) * gap + (len(groups) - 1) * group_gap
        # Shrink buttons (never below 24 px) if the frame is too narrow.
        size = max(24, min(size, (width - fixed - 2 * margin) // n))
        self.button_size = size

        buttons: list[Button] = []
        x = 2 * margin  # panel has `margin` padding inside a `margin` offset
        y = 2 * margin
        for gi, group in enumerate(groups):
            if gi:
                x += group_gap - gap
            for action, value in group:
                buttons.append(Button(action, value, (x, y, x + size, y + size)))
                x += size + gap
        return buttons

    @property
    def panel_rect(self) -> Rect:
        """The rounded background behind all buttons."""
        x1 = self.buttons[-1].rect[2] + self.margin
        y1 = self.buttons[0].rect[3] + self.margin
        return self.margin, self.margin, x1, y1

    @property
    def height(self) -> int:
        """Bottom edge of the toolbar panel, in pixels from the top."""
        return self.panel_rect[3]

    # --- state ---------------------------------------------------------------
    @property
    def color(self) -> Color:
        return self.colors[self.selected]

    @property
    def brush_thickness(self) -> int:
        return self.brush_sizes[self.size_index]

    def is_selected(self, button: Button) -> bool:
        if button.action == Action.COLOR:
            return not self.eraser and button.value == self.selected
        if button.action == Action.SIZE:
            return button.value == self.size_index
        if button.action == Action.ERASER:
            return self.eraser
        return False

    # --- input ---------------------------------------------------------------
    def contains(self, point: Point | None) -> bool:
        """True when the point is over the toolbar panel (the app shouldn't paint there)."""
        if point is None:
            return False
        x0, y0, x1, y1 = self.panel_rect
        return x0 <= point[0] <= x1 and y0 <= point[1] <= y1

    def hit_test(self, point: Point | None) -> Button | None:
        """The button under the point, or None."""
        if point is None:
            return None
        for b in self.buttons:
            if b.contains(point):
                return b
        return None

    def button_for(self, key: tuple[Action, int] | None) -> Button | None:
        for b in self.buttons:
            if b.key == key:
                return b
        return None

    @property
    def hovered(self) -> Button | None:
        """The button currently being dwelled on (for drawing the progress ring)."""
        return self.button_for(self.dwell.target)

    @property
    def dwell_progress(self) -> float:
        return self.dwell.progress

    def update(self, cursor: Point | None, active: bool, now: float) -> ToolbarEvent | None:
        """Feed the cursor once per frame. `active` is False when the hand isn't pointing."""
        if not active or cursor is None:
            self.dwell.reset()
            return None
        hit = self.hit_test(cursor)
        fired = self.dwell.update(hit.key if hit else None, now)
        if fired is None:
            return None
        return self.select(*fired)

    def select(self, action: Action, value: int = 0) -> ToolbarEvent:
        """Apply a button's effect on toolbar state and return the event for the app.

        Also used for keyboard shortcuts, so keys and buttons behave the same.
        """
        if action == Action.COLOR:
            self.selected = value % len(self.colors)
            self.eraser = False
        elif action == Action.SIZE:
            self.size_index = value % len(self.brush_sizes)
        elif action == Action.ERASER:
            self.eraser = not self.eraser
        return ToolbarEvent(action, value)
