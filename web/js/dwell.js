// Dwell-to-select: hold the cursor on a button for a while to press it.
// Passing over a button by accident does nothing. Pure logic, times in ms.
// A port of src/airdraw/ui/dwell.py plus the "is the hand pointing" rule from
// src/airdraw/ui/toolbar.py / app.py.

import { Gesture } from "./gestures.js";

/** Gestures that point at toolbar buttons: index finger alone, or index + middle. */
export const POINTING_GESTURES = Object.freeze([Gesture.DRAW, Gesture.HOVER]);

export const isPointing = (gesture) => POINTING_GESTURES.includes(gesture);

/** Id of the first rect containing the point, or null. rects: [{id, x, y, w, h}]. */
export function hitTest(point, rects, padding = 0) {
  if (!point) return null;
  for (const r of rects) {
    if (point.x >= r.x - padding && point.x <= r.x + r.w + padding
      && point.y >= r.y - padding && point.y <= r.y + r.h + padding) {
      return r.id;
    }
  }
  return null;
}

export class DwellSelector {
  /**
   * @param dwellMs  rest this long on a button to press it
   * @param graceMs  leaving a button for less than this (a jittery frame off the
   *                 edge) keeps the progress. A *different* button restarts at once.
   */
  constructor(dwellMs = 600, graceMs = 150) {
    this.dwellMs = Math.max(0, dwellMs);
    this.graceMs = Math.max(0, graceMs);
    this.reset();
  }

  reset() {
    this.target = null;
    this.progress = 0;
    this._start = 0;
    this._lastSeen = 0;
    this._fired = false;
  }

  /**
   * Call every frame with the button under the cursor (or null).
   * @returns {{target: string|null, progress: number, fired: string|null}}
   *   fired is the button id on the one frame it gets pressed. A button fires
   *   once per visit: move off it and back to press it again.
   */
  update(target, timeMs) {
    if (target === null) {
      if (this.target !== null && timeMs - this._lastSeen > this.graceMs) this.reset();
      // Inside the grace period: keep target and progress as they are.
      return { target: this.target, progress: this.progress, fired: null };
    }
    if (target !== this.target) {
      this.target = target;
      this._start = timeMs;
      this._fired = false;
    }
    this._lastSeen = timeMs;
    if (this._fired) {
      this.progress = 1;
      return { target, progress: 1, fired: null };
    }
    this.progress = this.dwellMs === 0 ? 1 : Math.min(1, Math.max(0, (timeMs - this._start) / this.dwellMs));
    let fired = null;
    if (this.progress >= 1) {
      this._fired = true;
      fired = target;
    }
    return { target, progress: this.progress, fired };
  }
}

/**
 * Per-frame toolbar logic for the hand cursor: which button is pointed at, the
 * dwell ring, and whether the cursor is over the toolbar (so the app must not
 * paint there). Works like the Python Toolbar.update(cursor, pointing, now).
 */
export class ToolbarDwell {
  constructor({ dwellMs = 600, graceMs = 150, padding = 4 } = {}) {
    this.selector = new DwellSelector(dwellMs, graceMs);
    this.padding = padding;
  }

  /**
   * @param gesture  debounced gesture this frame
   * @param cursor   {x, y} in canvas pixels, or null
   * @param buttons  button rects [{id, x, y, w, h}] in the same pixels
   * @param panels   toolbar areas where painting is blocked (default: the buttons)
   * @returns {{target, progress, fired, overToolbar: boolean}}
   */
  update({ gesture, cursor, buttons, panels = buttons, timeMs }) {
    const target = isPointing(gesture) ? hitTest(cursor, buttons, this.padding) : null;
    const d = this.selector.update(target, timeMs);
    const overToolbar = hitTest(cursor, panels, this.padding) !== null;
    return { ...d, overToolbar };
  }
}
