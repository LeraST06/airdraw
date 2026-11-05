// Turn hand landmarks into gestures. A port of src/airdraw/gestures/detector.py.
//
// Finger checks use distances from the wrist rather than "tip above knuckle",
// so they keep working when the hand is tilted or rotated.

import {
  INDEX_PIP, INDEX_TIP, MIDDLE_PIP, MIDDLE_TIP, PINKY_MCP, PINKY_PIP, PINKY_TIP,
  RING_PIP, RING_TIP, THUMB_IP, THUMB_TIP, WRIST,
} from "./landmarks.js";

export const Gesture = Object.freeze({
  NONE: "none",   // no hand visible
  IDLE: "idle",   // hand visible, no recognised gesture (e.g. fist)
  DRAW: "draw",   // only index finger up: paint
  HOVER: "hover", // index + middle up: move cursor without painting, pick tools
  ERASE: "erase", // open palm: erase under the palm
});

const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

/** [thumb, index, middle, ring, pinky]: true when that finger is extended. */
export function fingersUp(landmarks) {
  const wrist = landmarks[WRIST];
  const extended = (tip, pip) => dist(landmarks[tip], wrist) > dist(landmarks[pip], wrist) * 1.1;
  // Thumb: extended when its tip is clearly farther from the pinky base than its IP joint.
  const thumb = dist(landmarks[THUMB_TIP], landmarks[PINKY_MCP])
    > dist(landmarks[THUMB_IP], landmarks[PINKY_MCP]) * 1.1;
  return [
    thumb,
    extended(INDEX_TIP, INDEX_PIP),
    extended(MIDDLE_TIP, MIDDLE_PIP),
    extended(RING_TIP, RING_PIP),
    extended(PINKY_TIP, PINKY_PIP),
  ];
}

/** Gesture for a single frame, with no smoothing over time. */
export function classify(landmarks) {
  if (!landmarks) return Gesture.NONE;
  const [, index, middle, ring, pinky] = fingersUp(landmarks);
  if (index && middle && ring && pinky) return Gesture.ERASE;
  if (index && middle && !ring && !pinky) return Gesture.HOVER;
  if (index && !middle && !ring && !pinky) return Gesture.DRAW;
  return Gesture.IDLE;
}

/** Classifies each frame, but only switches gesture after it holds for a few frames. */
export class GestureDetector {
  constructor(stableFrames = 3) {
    this.stableFrames = Math.max(1, stableFrames);
    this.current = Gesture.NONE;
    this._candidate = Gesture.NONE;
    this._count = 0;
    this.raw = Gesture.NONE; // this frame's gesture before debouncing
  }

  update(landmarks) {
    const raw = classify(landmarks);
    this.raw = raw;
    if (raw === this.current) {
      this._candidate = raw;
      this._count = 0;
      return this.current;
    }
    if (raw === this._candidate) {
      this._count += 1;
    } else {
      this._candidate = raw;
      this._count = 1;
    }
    // Losing the hand takes effect immediately so strokes end cleanly.
    if (raw === Gesture.NONE || this._count >= this.stableFrames) {
      this.current = raw;
      this._count = 0;
    }
    return this.current;
  }

  reset() {
    this.raw = Gesture.NONE;
    this.current = Gesture.NONE;
    this._candidate = Gesture.NONE;
    this._count = 0;
  }
}
