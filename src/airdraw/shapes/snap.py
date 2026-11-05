"""Glue between shape recognition and the canvas."""

from __future__ import annotations

from typing import TYPE_CHECKING

from airdraw.shapes.recognize import ShapeResult, recognize, shape_to_points

if TYPE_CHECKING:
    from airdraw.canvas import Canvas
    from airdraw.config import Config


def snap_last_stroke(canvas: Canvas, config: Config) -> ShapeResult | None:
    """If the canvas's last finished stroke looks like a shape, replace it with a clean one.

    Uses only Canvas's public methods (undo + a new stroke), so it keeps working when
    the canvas internals change. Returns the shape, or None if nothing was snapped.
    """
    if not canvas.strokes or canvas.drawing:
        return None
    stroke = canvas.strokes[-1]
    if stroke.eraser:
        return None
    result = recognize(
        stroke.points,
        min_size=config.shape_min_size,
        tolerance=config.shape_tolerance,
        axis_snap_deg=config.shape_axis_snap_deg,
    )
    if result is None:
        return None
    canvas.undo()
    canvas.begin_stroke(stroke.color, stroke.thickness, brush=stroke.brush)
    for p in shape_to_points(result):
        canvas.add_point(p)
    canvas.end_stroke()
    return result
