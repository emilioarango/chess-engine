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
from moves import get_legal_moves  # noqa: E402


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
        board.to_fen(),
    )
