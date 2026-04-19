"""
FastAPI backend for HexaBlockSolver.

Endpoints:
  POST /api/analyze   — upload photo → detected board + pieces
  POST /api/solve     — board + pieces JSON → solution
  POST /api/analyze-and-solve — upload photo → solution in one call
  GET  /api/health    — liveness check
"""

import base64
import time
import logging
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from solver.hex_grid import HexSet
from solver.solver import solve, format_solution
from vision.detector import detect_puzzle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="HexaBlockSolver", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class HexCell(BaseModel):
    q: int
    r: int

class PieceInput(BaseModel):
    color: str = "#888888"
    cells: List[HexCell]

class SolveRequest(BaseModel):
    board: List[HexCell]
    pieces: List[PieceInput]

class SolveResponse(BaseModel):
    solved: bool
    solution: Optional[List[dict]] = None
    elapsed_ms: float


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/solve", response_model=SolveResponse)
def api_solve(req: SolveRequest):
    board: HexSet = frozenset((c.q, c.r) for c in req.board)
    pieces: List[HexSet] = [
        frozenset((c.q, c.r) for c in p.cells) for p in req.pieces
    ]
    colors = [p.color for p in req.pieces]

    total_piece_cells = sum(len(p) for p in pieces)
    if total_piece_cells != len(board):
        raise HTTPException(
            status_code=400,
            detail=f"Piece cells ({total_piece_cells}) != board cells ({len(board)}). "
                   "All pieces must exactly tile the board.",
        )

    t0 = time.perf_counter()
    solution = solve(board, pieces)
    elapsed = (time.perf_counter() - t0) * 1000

    if solution is None:
        return SolveResponse(solved=False, elapsed_ms=elapsed)

    return SolveResponse(
        solved=True,
        solution=format_solution(solution, colors),
        elapsed_ms=elapsed,
    )


@app.post("/api/analyze")
async def api_analyze(file: UploadFile = File(...)):
    data = await file.read()
    try:
        result = detect_puzzle(data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    debug_b64 = base64.b64encode(result["debug_image"]).decode()
    return {
        "board": result["board"],
        "pieces": result["pieces"],
        "hex_size_px": result["hex_size_px"],
        "debug_image_b64": debug_b64,
    }


@app.post("/api/analyze-and-solve")
async def api_analyze_and_solve(file: UploadFile = File(...)):
    data = await file.read()
    try:
        detected = detect_puzzle(data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    board: HexSet = frozenset((c["q"], c["r"]) for c in detected["board"])
    pieces: List[HexSet] = [
        frozenset((c["q"], c["r"]) for c in p["cells"]) for p in detected["pieces"]
    ]
    colors = [p["color"] for p in detected["pieces"]]

    t0 = time.perf_counter()
    solution = solve(board, pieces)
    elapsed = (time.perf_counter() - t0) * 1000

    debug_b64 = base64.b64encode(detected["debug_image"]).decode()

    return {
        "board": detected["board"],
        "pieces": detected["pieces"],
        "solved": solution is not None,
        "solution": format_solution(solution, colors) if solution else None,
        "elapsed_ms": elapsed,
        "debug_image_b64": debug_b64,
    }


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory="/app/frontend", html=True), name="frontend")
