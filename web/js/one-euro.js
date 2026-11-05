// One Euro filter (Casiez et al., 2012): smooths jitter when the hand is still,
// and lets fast moves through with little lag.
//
//   minCutoff  lower = smoother when slow (Hz)
//   beta       higher = less lag when fast (per unit of speed)
//   dCutoff    cutoff for the speed estimate (Hz)
// Timestamps are in milliseconds.

function alpha(cutoff, dtSec) {
  const tau = 1 / (2 * Math.PI * cutoff);
  return 1 / (1 + tau / dtSec);
}

export class OneEuroFilter {
  constructor({ minCutoff = 1.0, beta = 0.0, dCutoff = 1.0 } = {}) {
    this.minCutoff = minCutoff;
    this.beta = beta;
    this.dCutoff = dCutoff;
    this.reset();
  }

  reset() {
    this._x = null;
    this._dx = 0;
    this._t = null;
  }

  filter(value, timeMs) {
    if (this._x === null) {
      this._x = value;
      this._dx = 0;
      this._t = timeMs;
      return value;
    }
    const dt = (timeMs - this._t) / 1000;
    if (!(dt > 0)) return this._x; // same or older timestamp: keep last value
    this._t = timeMs;
    const rawDx = (value - this._x) / dt;
    this._dx += alpha(this.dCutoff, dt) * (rawDx - this._dx);
    const cutoff = this.minCutoff + this.beta * Math.abs(this._dx);
    this._x += alpha(cutoff, dt) * (value - this._x);
    return this._x;
  }
}

/** One Euro filter on a 2D point {x, y}. */
export class PointFilter {
  constructor(options = {}) {
    this.fx = new OneEuroFilter(options);
    this.fy = new OneEuroFilter(options);
  }

  reset() {
    this.fx.reset();
    this.fy.reset();
  }

  filter(point, timeMs) {
    return { x: this.fx.filter(point.x, timeMs), y: this.fy.filter(point.y, timeMs) };
  }
}
