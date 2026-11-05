// Per-frame hand processing with no DOM: landmarks -> gesture + smoothed cursor.

import { GestureDetector, Gesture } from "./gestures.js";
import { INDEX_TIP, MIDDLE_MCP, toPixels } from "./landmarks.js";
import { PointFilter } from "./one-euro.js";

export class HandPipeline {
  /**
   * @param {object} opts
   *   stableFrames  frames a gesture must hold (GestureDetector)
   *   graceMs       how long a lost hand keeps its last gesture
   *   smoothing     One Euro options for the cursor
   */
  constructor({ stableFrames = 3, graceMs = 150, smoothing = {} } = {}) {
    this.detector = new GestureDetector(stableFrames);
    this.graceMs = graceMs;
    // Separate filters for the fingertip and the palm, so switching between
    // drawing and erasing doesn't glide the cursor from one to the other.
    this.tip = new PointFilter(smoothing);
    this.palm = new PointFilter(smoothing);
    this.lastSeen = null;
    this.lastCursor = null;
  }

  /**
   * @param landmarks  21 {x, y} points (normalized, already mirrored if needed), or null
   * @param timeMs     frame time in ms
   * @returns {{gesture: string, cursor: {x:number,y:number}|null, lost: boolean, settled: boolean}}
   *   lost     the hand is missing but still inside the grace period
   *   settled  this frame agrees with the debounced gesture. While a switch is
   *            pending (e.g. draw -> fist) it is false, so the app can stop adding
   *            points instead of painting a tail while the hand changes pose.
   */
  update(landmarks, timeMs, width, height) {
    if (landmarks) {
      this.lastSeen = timeMs;
      const gesture = this.detector.update(landmarks);
      const tip = this.tip.filter(toPixels(landmarks[INDEX_TIP], width, height), timeMs);
      const palm = this.palm.filter(toPixels(landmarks[MIDDLE_MCP], width, height), timeMs);
      this.lastCursor = gesture === Gesture.ERASE ? palm : tip;
      return { gesture, cursor: this.lastCursor, lost: false, settled: this.detector.raw === gesture };
    }
    if (this.lastSeen !== null && timeMs - this.lastSeen <= this.graceMs) {
      return { gesture: this.detector.current, cursor: this.lastCursor, lost: true, settled: false };
    }
    // Hand is gone: reset so the next appearance doesn't drag from the old spot.
    this.detector.update(null);
    this.tip.reset();
    this.palm.reset();
    this.lastSeen = null;
    this.lastCursor = null;
    return { gesture: Gesture.NONE, cursor: null, lost: false, settled: true };
  }
}
