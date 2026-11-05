// Build fake hands for tests, no camera needed. A port of tests/handmaker.py.
//
//   makeHand({ index: true })                    only index finger up
//   makeHand({ index: true, middle: true })      peace sign
//   makeHand({ thumb, index, middle, ring, pinky: true })  open palm
//   makeHand({ index: true, angle: 45 })         rotated hand

// Base knuckle (MCP) offsets from the wrist for thumb..pinky, hand pointing up (-y).
const MCP = [[-0.06, -0.06], [-0.035, -0.16], [0.0, -0.17], [0.035, -0.16], [0.065, -0.14]];
// Bone lengths per finger: (mcp->pip, pip->dip, dip->tip)
const BONES = [[0.04, 0.035, 0.03], [0.05, 0.03, 0.025], [0.055, 0.035, 0.028],
  [0.05, 0.032, 0.025], [0.04, 0.025, 0.022]];

export const OPEN_PALM = { thumb: true, index: true, middle: true, ring: true, pinky: true };

export function makeHand({
  thumb = false, index = false, middle = false, ring = false, pinky = false,
  center = [0.5, 0.75], angle = 0, scale = 1,
} = {}) {
  const up = [thumb, index, middle, ring, pinky];
  const pts = new Array(21).fill(null).map(() => [0, 0]);
  for (let f = 0; f < 5; f++) {
    const [mx, my] = MCP[f];
    const direction = f === 0 ? (up[f] ? [-0.8, -0.6] : [0.7, -0.4]) : [0, -1];
    const joints = [[mx, my]];
    let x = mx, y = my;
    BONES[f].forEach((length, j) => {
      let dx, dy;
      if (up[f] || f === 0) {
        [dx, dy] = direction;
      } else {
        // Curl: each bone turns further back toward the palm.
        const turn = (j + 1) * 1.2;
        dx = 0;
        dy = -Math.cos(turn);
      }
      x += dx * length;
      y += dy * length;
      joints.push([x, y]);
    });
    joints.forEach((p, k) => { pts[1 + f * 4 + k] = p; });
  }
  const a = (angle * Math.PI) / 180;
  const [cx, cy] = center;
  return pts.map(([x, y]) => ({
    x: cx + scale * (x * Math.cos(a) - y * Math.sin(a)),
    y: cy + scale * (x * Math.sin(a) + y * Math.cos(a)),
    z: 0,
  }));
}

/** Move a hand so its index fingertip lands on (x, y), normalized. */
export function moveTipTo(hand, x, y) {
  const dx = x - hand[8].x, dy = y - hand[8].y;
  return hand.map((p) => ({ x: p.x + dx, y: p.y + dy, z: p.z }));
}

/** Small deterministic pseudo-random generator, so noisy tests are repeatable. */
export function rng(seed = 1) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}
