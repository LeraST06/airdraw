// All settings for the web app in one place (like src/airdraw/config.py).
// Colors here are CSS colors (RGB), not BGR like the Python app.

// Pinned MediaPipe Tasks Vision version. The model and wasm are loaded from these URLs.
export const MEDIAPIPE_VERSION = "1.1.1";

export const config = {
  mediapipe: {
    bundleUrl: `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/vision_bundle.mjs`,
    wasmUrl: `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/wasm`,
    modelUrl: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
    numHands: 1,
    minHandDetectionConfidence: 0.6,
    minTrackingConfidence: 0.5,
  },

  camera: { width: 1280, height: 720 },
  mirror: true, // flip the camera so it behaves like a mirror

  // Frames a new gesture must hold before it takes effect (reduces flicker).
  gestureStableFrames: 3,
  // A missed detection shorter than this keeps the current stroke going.
  lostHandGraceMs: 150,

  // One Euro filter for the cursor, in canvas pixels (see js/one-euro.js).
  smoothing: { minCutoff: 1.2, beta: 0.012, dCutoff: 1.0 },

  // Point (index, or index + middle) at a toolbar button this long to press it.
  dwellMs: 600,
  // Brief slips off a button (cursor jitter) shorter than this don't reset the ring.
  dwellGraceMs: 150,

  // Same colors as the Python app's palette.
  palette: [
    { name: "Red", color: "#ff3c3c" },
    { name: "Orange", color: "#ffb43c" },
    { name: "Yellow", color: "#e6e63c" },
    { name: "Green", color: "#5ac85a" },
    { name: "Blue", color: "#3ca0ff" },
    { name: "Purple", color: "#b45adc" },
    { name: "White", color: "#ffffff" },
  ],
  brushSizes: [
    { name: "Small", size: 4 },
    { name: "Medium", size: 8 },
    { name: "Large", size: 16 },
  ],
  defaultBrush: 1,

  // Shape snapping (js/shapes.js, same thresholds as the Python Config): a finished
  // stroke that looks like a line, circle, ellipse, rectangle or triangle becomes a
  // clean one. Toggle with G or the toolbar button. Sizes are in px at 1280 wide.
  shapeSnapping: true,
  shapeMinSize: 40,        // px; smaller strokes are never snapped
  shapeTolerance: 0.03,    // max fit error / shape size; lower = stricter
  shapeAxisSnapDeg: 8,     // straighten lines/rectangles this close to level
  eraserSize: 60,
  saveBackground: "#ffffff",
};
