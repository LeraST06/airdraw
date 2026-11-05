// Browser main loop: camera -> HandLandmarker -> HandPipeline -> drawing -> screen.
// The logic lives in the other modules (tested with `node --test`); this file is DOM glue.

import { config } from "./config.js";
import { ToolbarDwell } from "./dwell.js";
import { Drawing, pngFileName, renderStroke, renderStrokes } from "./drawing.js";
import { Gesture } from "./gestures.js";
import { HAND_CONNECTIONS, mirrorLandmarks } from "./landmarks.js";
import { HandPipeline } from "./pipeline.js";
import { snapLastStroke } from "./shapes.js";

const $ = (id) => document.getElementById(id);
const video = $("video");
const view = $("view");
const ctx = view.getContext("2d");
const stage = $("stage");
const toolbar = $("toolbar");

// Paint layers: finished strokes are baked into `baked`; `live` = baked + current stroke.
const baked = document.createElement("canvas");
const live = document.createElement("canvas");
const bakedCtx = baked.getContext("2d");
const liveCtx = live.getContext("2d");

const drawing = new Drawing({ minDistance: 1.5 });
const pipeline = new HandPipeline({
  stableFrames: config.gestureStableFrames,
  graceMs: config.lostHandGraceMs,
  smoothing: config.smoothing,
});
const dwell = new ToolbarDwell({ dwellMs: config.dwellMs, graceMs: config.dwellGraceMs });

const state = {
  color: 0,
  brush: config.defaultBrush,
  snapping: config.shapeSnapping,
  scale: 1, // brush sizes are tuned for 1280 px wide video
  bakedVersion: -1,
  landmarker: null,
  lastVideoTime: -1,
  lastFrameMs: 0,
  fps: 0,
  hovered: null,
};

// --- toolbar ---------------------------------------------------------------
function makeButton(cls, action, label) {
  const b = document.createElement("button");
  b.className = `tool ${cls}`;
  b.dataset.action = action;
  b.title = label;
  b.setAttribute("aria-label", label);
  return b;
}

config.palette.forEach((p, i) => {
  const b = makeButton("swatch", `color:${i}`, p.name);
  b.style.setProperty("--swatch", p.color);
  $("colors").append(b);
});
config.brushSizes.forEach((s, i) => {
  const b = makeButton("size", `size:${i}`, `${s.name} brush`);
  b.style.setProperty("--dot", `${Math.min(80, 18 + s.size * 3.5)}%`);
  $("sizes").append(b);
});
const buttons = [...toolbar.querySelectorAll(".tool")];
const groups = [...toolbar.querySelectorAll(".group")];

function refreshToolbar() {
  const color = config.palette[state.color].color;
  toolbar.style.setProperty("--brush-color", color);
  for (const b of buttons) {
    const [kind, value] = b.dataset.action.split(":");
    if (kind === "color") b.setAttribute("aria-pressed", String(+value === state.color));
    if (kind === "size") b.setAttribute("aria-pressed", String(+value === state.brush));
    if (kind === "snap") b.setAttribute("aria-pressed", String(state.snapping));
  }
}

function runAction(action) {
  const [kind, value] = action.split(":");
  if (kind === "color") state.color = +value;
  else if (kind === "size") state.brush = +value;
  else if (kind === "undo") toast(drawing.undo() ? "Undo" : "Nothing to undo");
  else if (kind === "clear") { drawing.clear(); toast("Cleared"); }
  else if (kind === "save") savePng();
  else if (kind === "snap") {
    state.snapping = !state.snapping;
    toast(`Shape snapping ${state.snapping ? "on" : "off"}`);
  }
  refreshToolbar();
}

toolbar.addEventListener("click", (e) => {
  const b = e.target.closest(".tool");
  if (b) runAction(b.dataset.action);
});
window.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const key = e.key.toLowerCase();
  if (key === "u") runAction("undo");
  else if (key === "c") runAction("clear");
  else if (key === "s") runAction("save");
  else if (key === "g") runAction("snap");
});

/** Elements as rects in canvas pixels, for hit-testing the hand cursor. */
function canvasRects(elements, id) {
  const s = view.getBoundingClientRect();
  const kx = view.width / s.width, ky = view.height / s.height;
  return elements.map((el, i) => {
    const r = el.getBoundingClientRect();
    return { id: id(el, i), x: (r.left - s.left) * kx, y: (r.top - s.top) * ky, w: r.width * kx, h: r.height * ky };
  });
}

function showDwell(target, progress) {
  if (state.hovered && state.hovered.dataset.action !== target) {
    state.hovered.classList.remove("hovered");
    state.hovered.style.setProperty("--dwell", 0);
    state.hovered = null;
  }
  if (target) {
    state.hovered = buttons.find((b) => b.dataset.action === target) ?? null;
    state.hovered?.classList.add("hovered");
    state.hovered?.style.setProperty("--dwell", progress);
  }
}

let toastTimer = 0;
function toast(text) {
  const el = $("toast");
  el.textContent = text;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 1400);
}

/** Finish the current stroke; if it looks like a shape, swap in a clean one. */
function finishStroke() {
  const stroke = drawing.endStroke();
  if (!stroke || stroke.eraser || !state.snapping) return;
  snapLastStroke(drawing, {
    minSize: config.shapeMinSize * state.scale,
    tolerance: config.shapeTolerance,
    axisSnapDeg: config.shapeAxisSnapDeg,
    spacing: 6 * state.scale,
  });
}

// --- saving ----------------------------------------------------------------
function savePng() {
  drawing.endStroke();
  syncBaked();
  if (drawing.isEmpty) {
    toast("Nothing to save yet");
    return;
  }
  const out = document.createElement("canvas");
  out.width = baked.width;
  out.height = baked.height;
  const o = out.getContext("2d");
  o.fillStyle = config.saveBackground;
  o.fillRect(0, 0, out.width, out.height);
  o.drawImage(baked, 0, 0);
  out.toBlob((blob) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = pngFileName();
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast("Saved");
  }, "image/png");
}

// --- rendering -------------------------------------------------------------
function syncBaked() {
  if (state.bakedVersion === drawing.version) return;
  renderStrokes(bakedCtx, drawing.strokes, baked.width, baked.height);
  state.bakedVersion = drawing.version;
}

function drawSkeleton(points) {
  ctx.save();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "rgba(220, 220, 220, 0.8)";
  ctx.beginPath();
  for (const [a, b] of HAND_CONNECTIONS) {
    ctx.moveTo(points[a].x, points[a].y);
    ctx.lineTo(points[b].x, points[b].y);
  }
  ctx.stroke();
  ctx.fillStyle = "#ff8c00";
  for (const p of points) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, 3.5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawCursor(cursor, gesture, color, brushSize) {
  ctx.save();
  ctx.lineWidth = 2.5;
  if (gesture === Gesture.DRAW) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(cursor.x, cursor.y, Math.max(4, brushSize / 2 + 2), 0, Math.PI * 2);
    ctx.fill();
  } else if (gesture === Gesture.ERASE) {
    ctx.strokeStyle = "#fff";
    ctx.beginPath();
    ctx.arc(cursor.x, cursor.y, (config.eraserSize * state.scale) / 2, 0, Math.PI * 2);
    ctx.stroke();
  } else if (gesture === Gesture.HOVER) {
    ctx.strokeStyle = color;
    ctx.beginPath();
    ctx.arc(cursor.x, cursor.y, 12, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
}

function render(landmarks, gesture, cursor) {
  const { width: w, height: h } = view;
  ctx.save();
  if (config.mirror) {
    ctx.translate(w, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(video, 0, 0, w, h);
  ctx.restore();

  syncBaked();
  liveCtx.clearRect(0, 0, w, h);
  liveCtx.drawImage(baked, 0, 0);
  if (drawing.current) renderStroke(liveCtx, drawing.current);
  ctx.drawImage(live, 0, 0);

  if (landmarks) drawSkeleton(landmarks.map((p) => ({ x: p.x * w, y: p.y * h })));
  if (cursor) {
    const brush = config.brushSizes[state.brush].size * state.scale;
    drawCursor(cursor, gesture, config.palette[state.color].color, brush);
  }
}

// --- main loop -------------------------------------------------------------
function frame() {
  requestAnimationFrame(frame);
  if (video.readyState < 2 || video.currentTime === state.lastVideoTime) return;
  state.lastVideoTime = video.currentTime;

  const now = performance.now();
  const result = state.landmarker.detectForVideo(video, now);
  let landmarks = result.landmarks?.[0] ?? null;
  if (landmarks && config.mirror) landmarks = mirrorLandmarks(landmarks);

  const { width: w, height: h } = view;
  const { gesture, cursor, settled } = pipeline.update(landmarks, now, w, h);

  // Pointing at a toolbar button (index, or index + middle) presses it after a short dwell.
  const d = dwell.update({
    gesture,
    cursor,
    buttons: canvasRects(buttons, (b) => b.dataset.action),
    panels: canvasRects(groups, (_, i) => `group:${i}`),
    timeMs: now,
  });
  showDwell(d.target, d.progress);
  if (d.fired) runAction(d.fired);

  // Painting and erasing (never on top of the toolbar).
  if ((gesture === Gesture.DRAW || gesture === Gesture.ERASE) && cursor && !d.overToolbar) {
    const eraser = gesture === Gesture.ERASE;
    if (!drawing.drawing || drawing.erasing !== eraser) {
      drawing.beginStroke({
        color: config.palette[state.color].color,
        size: (eraser ? config.eraserSize : config.brushSizes[state.brush].size) * state.scale,
        eraser,
      });
    }
    // Only add points when this frame agrees (not during a dropout or a pending switch).
    if (settled) drawing.addPoint(cursor);
  } else {
    finishStroke();
  }

  render(landmarks, gesture, cursor);

  const dt = now - state.lastFrameMs;
  state.lastFrameMs = now;
  if (dt > 0) state.fps = 0.9 * state.fps + 0.1 * (1000 / dt);
  const badge = $("gesture");
  badge.textContent = gesture;
  badge.dataset.gesture = gesture;
  $("fps").textContent = `${Math.round(state.fps)} fps`;
}

// --- startup ---------------------------------------------------------------
async function loadLandmarker() {
  const { FilesetResolver, HandLandmarker } = await import(config.mediapipe.bundleUrl);
  const fileset = await FilesetResolver.forVisionTasks(config.mediapipe.wasmUrl);
  const options = (delegate) => ({
    baseOptions: { modelAssetPath: config.mediapipe.modelUrl, delegate },
    runningMode: "VIDEO",
    numHands: config.mediapipe.numHands,
    minHandDetectionConfidence: config.mediapipe.minHandDetectionConfidence,
    minTrackingConfidence: config.mediapipe.minTrackingConfidence,
  });
  try {
    return await HandLandmarker.createFromOptions(fileset, options("GPU"));
  } catch (err) {
    console.warn("GPU delegate failed, falling back to CPU", err);
    return HandLandmarker.createFromOptions(fileset, options("CPU"));
  }
}

async function startCamera() {
  video.srcObject?.getTracks().forEach((t) => t.stop()); // from an earlier failed attempt
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: { facingMode: "user", width: { ideal: config.camera.width }, height: { ideal: config.camera.height } },
  });
  video.srcObject = stream;
  await video.play();
  if (!video.videoWidth) await new Promise((r) => video.addEventListener("loadedmetadata", r, { once: true }));
}

function cameraErrorMessage(err) {
  switch (err?.name) {
    case "NotAllowedError":
    case "SecurityError":
      return "Camera access was blocked. Allow the camera for this site (address bar → site settings), then reload.";
    case "NotFoundError":
    case "OverconstrainedError":
      return "No camera found. Plug one in and try again.";
    case "NotReadableError":
      return "The camera is in use by another app. Close it and try again.";
    default:
      return `Could not start: ${err?.message ?? err}`;
  }
}

async function start() {
  const button = $("start");
  const error = $("error");
  error.hidden = true;
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    error.textContent = "This page needs HTTPS (or localhost) and a browser with camera support.";
    error.hidden = false;
    return;
  }
  button.disabled = true;
  button.textContent = "Loading…";
  try {
    const [landmarker] = await Promise.all([
      loadLandmarker().catch((e) => {
        throw new Error(`Couldn't load the hand-tracking model (check your connection). ${e?.message ?? ""}`);
      }),
      startCamera(),
    ]);
    state.landmarker = landmarker;
  } catch (err) {
    // Camera failures are DOMExceptions with a specific name; model failures are plain Errors.
    error.textContent = err?.name === "Error" ? err.message : cameraErrorMessage(err);
    error.hidden = false;
    button.disabled = false;
    button.textContent = "Try again";
    return;
  }

  const w = video.videoWidth, h = video.videoHeight;
  for (const c of [view, baked, live]) {
    c.width = w;
    c.height = h;
  }
  state.scale = w / 1280;
  stage.style.setProperty("--aspect", `${w} / ${h}`);
  $("intro").hidden = true;
  stage.classList.remove("idle");
  toolbar.hidden = false;
  refreshToolbar();
  requestAnimationFrame(frame);
}

$("start").addEventListener("click", start);
refreshToolbar();
