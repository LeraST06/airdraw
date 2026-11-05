// MediaPipe hand landmark indices (21 points per hand), same as src/airdraw/types.py.
export const WRIST = 0;
export const THUMB_CMC = 1, THUMB_MCP = 2, THUMB_IP = 3, THUMB_TIP = 4;
export const INDEX_MCP = 5, INDEX_PIP = 6, INDEX_DIP = 7, INDEX_TIP = 8;
export const MIDDLE_MCP = 9, MIDDLE_PIP = 10, MIDDLE_DIP = 11, MIDDLE_TIP = 12;
export const RING_MCP = 13, RING_PIP = 14, RING_DIP = 15, RING_TIP = 16;
export const PINKY_MCP = 17, PINKY_PIP = 18, PINKY_DIP = 19, PINKY_TIP = 20;

export const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],          // thumb
  [0, 5], [5, 6], [6, 7], [7, 8],          // index
  [5, 9], [9, 10], [10, 11], [11, 12],     // middle
  [9, 13], [13, 14], [14, 15], [15, 16],   // ring
  [13, 17], [0, 17], [17, 18], [18, 19], [19, 20], // pinky + palm
];

/** Landmark position in pixels. Landmarks are {x, y, z} with x, y normalized to 0-1. */
export function toPixels(landmark, width, height) {
  return { x: landmark.x * width, y: landmark.y * height };
}

/** Flip landmarks horizontally, so they line up with a mirrored video. */
export function mirrorLandmarks(landmarks) {
  return landmarks.map((p) => ({ x: 1 - p.x, y: p.y, z: p.z ?? 0 }));
}
