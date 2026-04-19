"""
Backtracking solver for hex block puzzles.

Strategy:
  1. Always target the lexicographically smallest empty board cell.
  2. For each remaining piece, try every rotation at every offset that
     places at least one cell on the target.
  3. Recurse; backtrack on failure.

This anchoring trick prunes the search space dramatically because the
target cell must be covered by exactly one piece placement.
"""

from typing import List, Optional, Tuple
from .hex_grid import HexSet, all_rotations, Hex


PiecePlacement = Tuple[int, HexSet]   # (original piece index, placed cells)
Solution = List[PiecePlacement]


def solve(board: HexSet, pieces: List[HexSet]) -> Optional[Solution]:
    """
    Find a tiling of `board` using exactly the given `pieces`.
    Returns a list of (piece_index, placed_cells) or None if unsolvable.
    """
    if not board:
        return [] if not pieces else None
    if not pieces:
        return None

    target = min(board)
    rotations_cache = [all_rotations(p) for p in pieces]

    return _backtrack(board, list(range(len(pieces))), rotations_cache, target)


def _backtrack(
    board: HexSet,
    remaining_indices: List[int],
    rotations_cache: List[List[HexSet]],
    target: Hex,
) -> Optional[Solution]:
    if not board:
        return [] if not remaining_indices else None
    if not remaining_indices:
        return None

    for idx_pos, piece_idx in enumerate(remaining_indices):
        next_remaining = remaining_indices[:idx_pos] + remaining_indices[idx_pos + 1:]

        for rotation in rotations_cache[piece_idx]:
            # Try placing this rotation so each of its cells lands on target
            for anchor_q, anchor_r in rotation:
                dq = target[0] - anchor_q
                dr = target[1] - anchor_r
                placed = frozenset((q + dq, r + dr) for q, r in rotation)

                if placed <= board:
                    new_board = board - placed
                    new_target = min(new_board) if new_board else None

                    if new_target is None:
                        if not next_remaining:
                            return [(piece_idx, placed)]
                        continue

                    result = _backtrack(new_board, next_remaining, rotations_cache, new_target)
                    if result is not None:
                        return [(piece_idx, placed)] + result

    return None


def format_solution(solution: Solution, piece_colors: List[str]) -> List[dict]:
    """Convert solution to JSON-serializable format."""
    out = []
    for piece_idx, placed_cells in solution:
        out.append({
            "piece_index": piece_idx,
            "color": piece_colors[piece_idx] if piece_idx < len(piece_colors) else "#888888",
            "cells": [{"q": q, "r": r} for q, r in sorted(placed_cells)],
        })
    return out
