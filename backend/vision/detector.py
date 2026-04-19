"""
OpenCV-based detection of the hex board and pieces from a photo.

Pipeline:
  1. Resize + optionally correct perspective (requires 4 corner taps — skipped for now).
  2. Split image into board region (top ~55%) and piece tray (bottom ~45%).
  3. Detect hex cell centers in each region using contour analysis.
  4. Snap pixel centers to axial (q, r) coordinates.
  5. For the tray: cluster same-colored blobs into individual pieces.

Assumptions:
  - Photo taken roughly overhead (flat-top hexagons).
  - Board hexes are blue; piece hexes are saturated non-blue colors.
  - Minimum hex radius ~12 px at the working resolution.
"""

import math
import cv2
import numpy as np
from typing import List, Tuple, FrozenSet, Optional

from ..solver.hex_grid import pixel_to_hex, HexSet

# HSV color ranges for piece detection (H in [0,179], S/V in [0,255])
# Each entry: (name, hex_color, lower_hsv, upper_hsv)
PIECE_COLOR_PROFILES = [
    ("orange",    "#FF8C00", np.array([5,  150, 150]), np.array([22, 255, 255])),
    ("yellow",    "#FFD700", np.array([23, 150, 150]), np.array([38, 255, 255])),
    ("green",     "#32CD32", np.array([45, 120, 120]), np.array([80, 255, 255])),
    ("cyan",      "#00CED1", np.array([81, 120, 120]), np.array([100,255, 255])),
    ("blue_piece","#4169E1", np.array([101,150, 100]), np.array([125,255, 255])),
    ("pink",      "#FF69B4", np.array([145,100, 150]), np.array([175,255, 255])),
    ("red",       "#FF4444", np.array([0,  150, 150]), np.array([5,  255, 255])),
]

# Board hexes: bright blue
BOARD_HSV_LOWER = np.array([100, 100, 80])
BOARD_HSV_UPPER = np.array([135, 255, 255])


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_puzzle(image_bytes: bytes) -> dict:
    """
    Given raw image bytes, return:
      {
        "board": [[q, r], ...],
        "pieces": [
          {"color": "#rrggbb", "cells": [[q, r], ...]},
          ...
        ],
        "hex_size_px": float,   # estimated hex radius in pixels
        "debug_image": bytes,   # annotated JPEG for debugging
      }
    Raises ValueError if detection fails.
    """
    img = _decode_image(image_bytes)
    img = _resize(img, max_dim=1200)

    h, w = img.shape[:2]
    board_region = img[: int(h * 0.58), :]
    tray_region  = img[int(h * 0.58):, :]

    board_cells, hex_size = _detect_board_cells(board_region)
    if not board_cells:
        raise ValueError("Could not detect board hexagons. Try a clearer, overhead photo.")

    pieces = _detect_pieces(tray_region, hex_size)

    debug_img = _draw_debug(img, board_cells, pieces, int(h * 0.58), hex_size)
    _, debug_bytes = cv2.imencode(".jpg", debug_img, [cv2.IMWRITE_JPEG_QUALITY, 85])

    return {
        "board": [{"q": q, "r": r} for q, r in sorted(board_cells)],
        "pieces": pieces,
        "hex_size_px": hex_size,
        "debug_image": debug_bytes.tobytes(),
    }


# ---------------------------------------------------------------------------
# Board detection
# ---------------------------------------------------------------------------

def _detect_board_cells(region: np.ndarray) -> Tuple[HexSet, float]:
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, BOARD_HSV_LOWER, BOARD_HSV_UPPER)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _kernel(5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  _kernel(3))

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    centers = []
    areas   = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 200:
            continue
        M = cv2.moments(cnt)
        if M["m00"] == 0:
            continue
        cx = M["m10"] / M["m00"]
        cy = M["m01"] / M["m00"]
        centers.append((cx, cy))
        areas.append(area)

    if not centers:
        return frozenset(), 0.0

    # Estimate hex size from median contour area (area ≈ 2.598 * r²)
    med_area = float(np.median(areas))
    hex_size  = math.sqrt(med_area / 2.598)

    axial_cells = frozenset(pixel_to_hex(x, y, hex_size) for x, y in centers)
    return axial_cells, hex_size


# ---------------------------------------------------------------------------
# Piece detection
# ---------------------------------------------------------------------------

def _detect_pieces(region: np.ndarray, hex_size: float) -> List[dict]:
    if hex_size < 1:
        hex_size = 20.0

    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    pieces = []

    for name, hex_color, lower, upper in PIECE_COLOR_PROFILES:
        mask = cv2.inRange(hsv, lower, upper)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _kernel(5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  _kernel(3))

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        # Each connected blob = one piece
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 150:
                continue

            piece_mask = np.zeros(region.shape[:2], dtype=np.uint8)
            cv2.drawContours(piece_mask, [cnt], -1, 255, -1)

            cells = _extract_hex_centers_from_mask(piece_mask, hex_size)
            if not cells:
                continue

            # Normalize cells relative to their own min
            min_q = min(q for q, r in cells)
            min_r = min(r for q, _ in cells for r in [_] if q == min_q)
            norm_cells = frozenset((q - min_q, r - min_r) for q, r in cells)

            pieces.append({
                "color": hex_color,
                "name": name,
                "cells": [{"q": q, "r": r} for q, r in sorted(norm_cells)],
            })

    return pieces


def _extract_hex_centers_from_mask(mask: np.ndarray, hex_size: float) -> FrozenSet:
    """Find sub-hex blob centers within a mask and snap to axial coords."""
    # Erode slightly then find connected components
    k = max(1, int(hex_size * 0.4))
    eroded = cv2.erode(mask, _kernel(k))
    contours, _ = cv2.findContours(eroded, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    centers = []
    for cnt in contours:
        if cv2.contourArea(cnt) < 30:
            continue
        M = cv2.moments(cnt)
        if M["m00"] == 0:
            continue
        centers.append((M["m10"] / M["m00"], M["m01"] / M["m00"]))

    if not centers:
        # Fallback: use centroid of whole mask
        M = cv2.moments(mask)
        if M["m00"] > 0:
            centers = [(M["m10"] / M["m00"], M["m01"] / M["m00"])]

    return frozenset(pixel_to_hex(x, y, hex_size) for x, y in centers)


# ---------------------------------------------------------------------------
# Debug drawing
# ---------------------------------------------------------------------------

def _draw_debug(img, board_cells, pieces, tray_y_offset, hex_size):
    out = img.copy()
    # Draw board cells
    for q, r in board_cells:
        x, y = _axial_to_pixel_approx(q, r, hex_size)
        cv2.circle(out, (int(x), int(y)), int(hex_size * 0.4), (0, 255, 0), 2)

    # Draw piece cells
    for piece in pieces:
        color_bgr = _hex_to_bgr(piece["color"])
        for cell in piece["cells"]:
            q, r = cell["q"], cell["r"]
            x, y = _axial_to_pixel_approx(q, r, hex_size)
            cv2.circle(out, (int(x), int(y + tray_y_offset)), int(hex_size * 0.4), color_bgr, 2)

    return out


def _axial_to_pixel_approx(q, r, size):
    x = size * 1.5 * q
    y = size * (math.sqrt(3) / 2 * q + math.sqrt(3) * r)
    return x + 100, y + 100


def _hex_to_bgr(hex_color: str):
    hex_color = hex_color.lstrip("#")
    r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
    return (b, g, r)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _decode_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image.")
    return img


def _resize(img: np.ndarray, max_dim: int) -> np.ndarray:
    h, w = img.shape[:2]
    scale = min(max_dim / max(h, w), 1.0)
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def _kernel(size: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
