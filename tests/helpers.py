"""Shared test helpers.

Tests import the v2 engine from the repository root. Run them from the root:

    python -B -m unittest discover -s tests -v
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from board import Board  # noqa: E402
from moves import get_legal_moves, is_in_check  # noqa: E402


def perft(board: Board, depth: int) -> int:
    """Count leaf nodes of the legal move tree to `depth` plies.

    Perft is the standard correctness check for move generators: the counts
    for well-known positions are published, so any mismatch means a bug in
    move generation or in make/undo.
    """
    if depth == 0:
        return 1
    moves = get_legal_moves(board)
    if depth == 1:
        # "Bulk counting": the leaves are just the legal moves, so we skip
        # making them. This changes speed only, not the count.
        return len(moves)
    total = 0
    for move in moves:
        board.make_move(move)
        total += perft(board, depth - 1)
        board.undo_move()
    return total


def _attacker_mates_within(board: Board, n: int) -> bool:
    """Side to move can force checkmate within `n` of its own moves."""
    for move in get_legal_moves(board):
        board.make_move(move)
        try:
            if _defender_is_lost(board, n):
                return True
        finally:
            board.undo_move()
    return False


def _defender_is_lost(board: Board, n: int) -> bool:
    """Side to move is checkmated now, or every reply allows mate within n-1."""
    replies = get_legal_moves(board)
    if not replies:
        return is_in_check(board, board.turn)   # stalemate is not a loss
    if n <= 1:
        return False
    for reply in replies:
        board.make_move(reply)
        try:
            if not _attacker_mates_within(board, n - 1):
                return False
        finally:
            board.undo_move()
    return True


def mate_in(board: Board, max_n: int = 3):
    """Independent brute-force mate solver used to check search mate scores.

    Uses only legal move generation (no evaluation, no pruning), so it shares
    no logic with the search under test. Returns:
      +n  if the side to move forces mate in n moves (shortest n),
      -n  if the side to move is checkmated in n moves at the latest
          against best defence (0 means already checkmated),
      None if neither holds within max_n.
    """
    if not get_legal_moves(board) and is_in_check(board, board.turn):
        return 0
    for n in range(1, max_n + 1):
        if _attacker_mates_within(board, n):
            return n
    for n in range(1, max_n + 1):
        if _defender_is_lost(board, n + 1) and not _defender_is_lost(board, n):
            return -n
    return None


MATERIAL = {'P': 100, 'N': 300, 'B': 300, 'R': 500, 'Q': 900, 'K': 0}
SOLVER_MATE = 100_000


def material_balance(board: Board) -> int:
    """Plain material count, White's view (independent of evaluate.py)."""
    total = 0
    for row in board.squares:
        for p in row:
            if p != '.':
                total += MATERIAL[p.upper()] if p.isupper() else -MATERIAL[p.upper()]
    return total


def material_minimax(board: Board, depth: int) -> int:
    """Full-width minimax on material only: no evaluation terms, no pruning,
    no ordering, so it shares nothing with the engine's search. Checkmate
    scores +/-SOLVER_MATE (sooner is better), stalemate 0. White's view."""
    moves = get_legal_moves(board)
    if not moves:
        if is_in_check(board, board.turn):
            score = SOLVER_MATE + depth           # more depth left = sooner mate
            return -score if board.turn == 'w' else score
        return 0
    if depth == 0:
        return material_balance(board)
    best = None
    for move in moves:
        board.make_move(move)
        value = material_minimax(board, depth - 1)
        board.undo_move()
        if best is None or (value > best if board.turn == 'w' else value < best):
            best = value
    return best


def material_solutions(board: Board, depth: int):
    """(best value, set of first moves reaching it) under material_minimax."""
    results = {}
    for move in get_legal_moves(board):
        board.make_move(move)
        results[move.to_algebraic()] = material_minimax(board, depth - 1)
        board.undo_move()
    best = max(results.values()) if board.turn == 'w' else min(results.values())
    return best, {m for m, v in results.items() if v == best}


def mate_solutions(board: Board, n: int):
    """Set of first moves that force checkmate within n moves."""
    found = set()
    for move in get_legal_moves(board):
        board.make_move(move)
        try:
            if _defender_is_lost(board, n):
                found.add(move.to_algebraic())
        finally:
            board.undo_move()
    return found


def snapshot(board: Board):
    """Every piece of board state that make/undo must preserve."""
    return (
        tuple(tuple(row) for row in board.squares),
        board.turn,
        tuple(sorted(board.castling.items())),
        board.en_passant,
        board.halfmove_clock,
        board.fullmove_number,
        len(board.history),
        tuple(getattr(board, "keys", ())),   # repetition key stack (Phase 1+)
        tuple(sorted(getattr(board, "king_sq", {}).items())),  # Phase 2+
        board.to_fen(),
    )
