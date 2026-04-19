"use strict";

// ---------------------------------------------------------------------------
// Hex rendering helpers (flat-top, axial coords)
// ---------------------------------------------------------------------------

const SQRT3 = Math.sqrt(3);

function hexToPixel(q, r, size) {
  return {
    x: size * 1.5 * q,
    y: size * (SQRT3 / 2 * q + SQRT3 * r),
  };
}

function hexCorners(cx, cy, size) {
  const pts = [];
  for (let i = 0; i < 6; i++) {
    const angle = Math.PI / 180 * (60 * i);   // flat-top: 0°,60°,...
    pts.push({ x: cx + size * Math.cos(angle), y: cy + size * Math.sin(angle) });
  }
  return pts;
}

function drawHex(ctx, cx, cy, size, fill, stroke) {
  const pts = hexCorners(cx, cy, size);
  ctx.beginPath();
  ctx.moveTo(pts[0].x, pts[0].y);
  for (let i = 1; i < 6; i++) ctx.lineTo(pts[i].x, pts[i].y);
  ctx.closePath();
  if (fill)   { ctx.fillStyle   = fill;   ctx.fill();   }
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.5; ctx.stroke(); }
}

function fitHexGrid(cells, canvasEl, padding = 28) {
  if (!cells.length) return { size: 20, ox: 0, oy: 0 };
  const SIZE_PROBE = 100;
  const pts = cells.map(({ q, r }) => hexToPixel(q, r, SIZE_PROBE));
  const minX = Math.min(...pts.map(p => p.x));
  const maxX = Math.max(...pts.map(p => p.x));
  const minY = Math.min(...pts.map(p => p.y));
  const maxY = Math.max(...pts.map(p => p.y));
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;

  const W = canvasEl.clientWidth  || 300;
  const H = canvasEl.clientHeight || 300;
  const size = Math.min(
    (W - padding * 2) / (spanX / SIZE_PROBE + 2),
    (H - padding * 2) / (spanY / SIZE_PROBE + 2),
    40,
  );

  const scaled = cells.map(({ q, r }) => hexToPixel(q, r, size));
  const sMinX  = Math.min(...scaled.map(p => p.x));
  const sMinY  = Math.min(...scaled.map(p => p.y));
  const sMaxX  = Math.max(...scaled.map(p => p.x));
  const sMaxY  = Math.max(...scaled.map(p => p.y));
  const ox = (W - (sMaxX - sMinX)) / 2 - sMinX;
  const oy = (H - (sMaxY - sMinY)) / 2 - sMinY;

  canvasEl.width  = W;
  canvasEl.height = Math.max(H, (sMaxY - sMinY) + padding * 2);
  return { size, ox, oy };
}


// ---------------------------------------------------------------------------
// Draw board (empty grid)
// ---------------------------------------------------------------------------

function drawBoard(canvasEl, boardCells) {
  const ctx = canvasEl.getContext("2d");
  ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);
  const { size, ox, oy } = fitHexGrid(boardCells, canvasEl);
  for (const { q, r } of boardCells) {
    const { x, y } = hexToPixel(q, r, size);
    drawHex(ctx, x + ox, y + oy, size * 0.94, "#1e2a5e", "#5566cc");
  }
}


// ---------------------------------------------------------------------------
// Draw pieces (mini preview)
// ---------------------------------------------------------------------------

function drawPieces(canvasEl, pieces) {
  const ctx = canvasEl.getContext("2d");
  ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);
  if (!pieces.length) return;

  const cols = Math.ceil(Math.sqrt(pieces.length));
  const cellW = (canvasEl.clientWidth || 300) / cols;
  const cellH = cellW;
  canvasEl.width  = canvasEl.clientWidth || 300;
  canvasEl.height = Math.ceil(pieces.length / cols) * cellH;

  pieces.forEach((piece, i) => {
    const col = i % cols;
    const row = Math.floor(i / cols);
    const ox  = col * cellW + cellW / 2;
    const oy  = row * cellH + cellH / 2;

    const size = 14;
    for (const { q, r } of piece.cells) {
      const { x, y } = hexToPixel(q, r, size);
      drawHex(ctx, x + ox, y + oy, size * 0.9, piece.color, "#000");
    }
  });
}


// ---------------------------------------------------------------------------
// Draw solution
// ---------------------------------------------------------------------------

function drawSolution(canvasEl, boardCells, solution) {
  const ctx = canvasEl.getContext("2d");
  ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);

  const { size, ox, oy } = fitHexGrid(boardCells, canvasEl);

  // Empty board first (dim)
  for (const { q, r } of boardCells) {
    const { x, y } = hexToPixel(q, r, size);
    drawHex(ctx, x + ox, y + oy, size * 0.94, "#111830", "#333");
  }

  // Placed pieces
  for (const placement of solution) {
    for (const { q, r } of placement.cells) {
      const { x, y } = hexToPixel(q, r, size);
      drawHex(ctx, x + ox, y + oy, size * 0.9, placement.color, "#000a");
    }
  }

  // Piece index labels
  ctx.font = `bold ${Math.max(8, size * 0.5)}px sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "rgba(0,0,0,0.6)";
  for (const placement of solution) {
    const qs = placement.cells.map(c => c.q);
    const rs = placement.cells.map(c => c.r);
    const cq = qs.reduce((a, b) => a + b, 0) / qs.length;
    const cr = rs.reduce((a, b) => a + b, 0) / rs.length;
    const { x, y } = hexToPixel(cq, cr, size);
    ctx.fillText(placement.piece_index + 1, x + ox, y + oy);
  }
}


// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

let state = {
  imageBlob: null,
  boardCells: [],
  pieces: [],
  solution: null,
  stream: null,
};


// ---------------------------------------------------------------------------
// DOM helpers
// ---------------------------------------------------------------------------

const $ = id => document.getElementById(id);

function setStatus(el, msg, type = "info") {
  el.textContent = msg;
  el.className   = `status ${type}`;
}

function showSection(id) {
  ["section-capture", "section-preview", "section-detected", "section-solution"]
    .forEach(s => $( s ).hidden = s !== id);
}


// ---------------------------------------------------------------------------
// Camera
// ---------------------------------------------------------------------------

$("btn-camera").addEventListener("click", async () => {
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment", width: { ideal: 1920 } }
    });
    const video = $("video");
    video.srcObject = state.stream;
    video.classList.add("active");
    video.style.display = "block";
    $("camera-controls").hidden = false;
  } catch (err) {
    alert("Camera access denied: " + err.message);
  }
});

$("btn-snap").addEventListener("click", () => {
  const video  = $("video");
  const canvas = $("canvas-capture");
  canvas.width  = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  stopCamera();

  canvas.toBlob(blob => {
    state.imageBlob = blob;
    $("img-preview").src = URL.createObjectURL(blob);
    $("img-debug").src   = "";
    showSection("section-preview");
  }, "image/jpeg", 0.92);
});

$("btn-cancel-camera").addEventListener("click", stopCamera);

function stopCamera() {
  if (state.stream) { state.stream.getTracks().forEach(t => t.stop()); state.stream = null; }
  const video = $("video");
  video.style.display = "none";
  video.classList.remove("active");
  $("camera-controls").hidden = true;
}

$("file-input").addEventListener("change", e => {
  const file = e.target.files[0];
  if (!file) return;
  state.imageBlob = file;
  $("img-preview").src = URL.createObjectURL(file);
  $("img-debug").src   = "";
  showSection("section-preview");
});

$("btn-retake").addEventListener("click", () => showSection("section-capture"));


// ---------------------------------------------------------------------------
// Analyze
// ---------------------------------------------------------------------------

$("btn-analyze").addEventListener("click", async () => {
  if (!state.imageBlob) return;
  const statusEl = $("analyze-status");
  $("btn-analyze").disabled = true;
  setStatus(statusEl, "Analyzing image…", "info");

  try {
    const form = new FormData();
    form.append("file", state.imageBlob, "puzzle.jpg");
    const res  = await fetch("/api/analyze", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed");

    state.boardCells = data.board;
    state.pieces     = data.pieces;

    if (data.debug_image_b64) {
      $("img-debug").src = "data:image/jpeg;base64," + data.debug_image_b64;
    }

    $("board-cell-count").textContent = data.board.length;
    $("piece-count").textContent      = data.pieces.length;

    // Render board + pieces previews
    const cb = $("canvas-board");
    cb.style.height = "240px";
    cb.height = 240;
    drawBoard(cb, state.boardCells);

    const cp = $("canvas-pieces");
    cp.style.height = "240px";
    cp.height = 240;
    drawPieces(cp, state.pieces);

    setStatus(statusEl, `Detected ${data.board.length} board cells and ${data.pieces.length} pieces.`, "ok");
    showSection("section-detected");
  } catch (err) {
    setStatus(statusEl, "Error: " + err.message, "error");
  } finally {
    $("btn-analyze").disabled = false;
  }
});

$("btn-reanalyze").addEventListener("click", () => showSection("section-preview"));


// ---------------------------------------------------------------------------
// Solve
// ---------------------------------------------------------------------------

$("btn-solve").addEventListener("click", async () => {
  const statusEl = $("solve-status");
  $("btn-solve").disabled = true;
  setStatus(statusEl, "Solving…", "info");

  try {
    const body = JSON.stringify({ board: state.boardCells, pieces: state.pieces });
    const res  = await fetch("/api/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Solve request failed");

    if (!data.solved) {
      setStatus(statusEl, "No solution found. Check that the detected pieces match the puzzle.", "error");
      return;
    }

    state.solution = data.solution;

    const cs = $("canvas-solution");
    cs.style.width  = "100%";
    cs.style.height = "420px";
    cs.width  = cs.clientWidth || 600;
    cs.height = 420;
    drawSolution(cs, state.boardCells, data.solution);

    $("solve-time").textContent = `Solved in ${data.elapsed_ms.toFixed(1)} ms`;
    showSection("section-solution");
  } catch (err) {
    setStatus(statusEl, "Error: " + err.message, "error");
  } finally {
    $("btn-solve").disabled = false;
  }
});


// ---------------------------------------------------------------------------
// New puzzle
// ---------------------------------------------------------------------------

$("btn-new").addEventListener("click", () => {
  state = { imageBlob: null, boardCells: [], pieces: [], solution: null, stream: null };
  $("img-preview").src = "";
  $("img-debug").src   = "";
  $("file-input").value = "";
  showSection("section-capture");
});
