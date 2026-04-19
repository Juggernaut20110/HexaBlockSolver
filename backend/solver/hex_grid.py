"""
Axial coordinate system for flat-top hexagonal grids.

Axial coords (q, r) map to pixel (x, y) via:
  x = hex_size * (3/2 * q)
  y = hex_size * (sqrt(3)/2 * q + sqrt(3) * r)

Rotation 60° CW in axial: (q, r) -> (q+r, -q)
"""

import math
from typing import FrozenSet, List, Tuple

Hex = Tuple[int, int]
HexSet = FrozenSet[Hex]

AXIAL_NEIGHBORS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1)]


def rotate_hex_60cw(q: int, r: int) -> Hex:
    return (q + r, -q)


def rotate_shape_60cw(shape: HexSet) -> HexSet:
    return frozenset(rotate_hex_60cw(q, r) for q, r in shape)


def normalize(shape: HexSet) -> HexSet:
    """Translate shape so its lexicographic minimum cell is at (0,0)."""
    min_q = min(q for q, r in shape)
    min_r = min(r for q, r in shape if q == min_q)
    return frozenset((q - min_q, r - min_r) for q, r in shape)


def all_rotations(shape: HexSet) -> List[HexSet]:
    """Return all unique rotations of a shape (up to 6)."""
    seen = set()
    rotations = []
    current = shape
    for _ in range(6):
        norm = normalize(current)
        if norm not in seen:
            seen.add(norm)
            rotations.append(norm)
        current = rotate_shape_60cw(current)
    return rotations


def hex_to_pixel(q: int, r: int, size: float) -> Tuple[float, float]:
    """Flat-top hex: convert axial to pixel center."""
    x = size * 1.5 * q
    y = size * (math.sqrt(3) / 2 * q + math.sqrt(3) * r)
    return x, y


def pixel_to_hex(x: float, y: float, size: float) -> Hex:
    """Flat-top hex: convert pixel to nearest axial coordinate."""
    q_frac = (2 / 3 * x) / size
    r_frac = (-1 / 3 * x + math.sqrt(3) / 3 * y) / size
    return axial_round(q_frac, r_frac)


def axial_round(q: float, r: float) -> Hex:
    """Round fractional axial coords to nearest hex."""
    s = -q - r
    rq, rr, rs = round(q), round(r), round(s)
    dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
    if dq > dr and dq > ds:
        rq = -rr - rs
    elif dr > ds:
        rr = -rq - rs
    return (rq, rr)


def bounding_box(shape: HexSet):
    qs = [q for q, r in shape]
    rs = [r for q, r in shape]
    return min(qs), max(qs), min(rs), max(rs)
