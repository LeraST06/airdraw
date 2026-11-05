// Dwell-to-select: hold the cursor on a button for a while to press it.
// Passing over a button by accident does nothing. Pure logic, times in ms.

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
  constructor(dwellMs = 600) {
    this.dwellMs = dwellMs;
    this.reset();
  }

  reset() {
    this.target = null;
    this._start = 0;
    this._fired = false;
  }

  /**
   * Call every frame with the button under the cursor (or null).
   * @returns {{target: string|null, progress: number, fired: string|null}}
   *   fired is the button id on the one frame it gets pressed. A button fires
   *   once per visit: move off it and back to press it again.
   */
  update(target, timeMs) {
    if (target !== this.target) {
      this.target = target;
      this._start = timeMs;
      this._fired = false;
    }
    if (target === null) return { target: null, progress: 0, fired: null };
    const progress = Math.min(1, Math.max(0, (timeMs - this._start) / this.dwellMs));
    let fired = null;
    if (progress >= 1 && !this._fired) {
      this._fired = true;
      fired = target;
    }
    return { target, progress, fired };
  }
}
