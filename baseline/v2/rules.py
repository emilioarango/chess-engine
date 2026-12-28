"""
rules.py — Game-ending rules: checkmate, stalemate and draws

Shared by the game loop (main.py) and the search (search.py), so the
engine and the referee always agree on what ends a game.

Draw rules implemented
  • Stalemate.
  • Fifty-move rule: 100 half-moves without a capture or pawn move.
  • Threefold repetition: the same position (see Board.position_key) three
    times with the same side to move.
  • Dead position by insufficient material: K v K, K+B v K, K+N v K, and
    positions with only kings and bishops whose bishops all stand on squares
    of one colour. No sequence of legal moves can mate in these.

Policy: under FIDE rules the fifty-move rule and threefold repetition must be
*claimed* by a player. In this program there is nobody to claim them, so the
game ends automatically as soon as either applies.

Precedence: checkmate is checked first, so a move that delivers mate on the
hundredth half-move wins rather than draws (FIDE Laws 9.3 and 5.1).
"""

from typing import NamedTuple, Optional

from board import Board
from moves import get_legal_moves, is_in_check


class GameResult(NamedTuple):
    score: str      # '1-0', '0-1' or '1/2-1/2' (PGN result notation)
    reason: str     # 'checkmate', 'stalemate', 'fifty-move rule', ...


def is_fifty_move_draw(board: Board) -> bool:
    return board.halfmove_clock >= 100


def is_insufficient_material(board: Board) -> bool:
    """True for the dead positions listed in the module docstring."""
    minors = []                       # (piece, square colour) of each N/B
    for r, row in enumerate(board.squares):
        for c, p in enumerate(row):
            if p == '.' or p in 'Kk':
                continue
            if p in 'PpRrQq':
                return False          # pawns, rooks and queens can always mate
            minors.append((p.upper(), (r + c) % 2))
            if len(minors) > 1 and any(kind == 'N' for kind, _ in minors):
                return False          # a knight plus any other piece can mate
    if len(minors) <= 1:
        return True                   # K v K, K+B v K, K+N v K
    # Only bishops remain: dead if every bishop is on the same square colour.
    return len({colour for _, colour in minors}) == 1


def repetition_count(board: Board) -> int:
    """
    How many times the current position has occurred, counting itself.

    Only positions since the last capture or pawn move can match, because
    those moves can never be undone; and only every second earlier position
    has the same side to move. So we step back two plies at a time, at most
    halfmove_clock plies.
    """
    keys = board.keys
    current = keys[-1]
    limit = min(board.halfmove_clock, len(keys) - 1)
    count = 1
    for back in range(2, limit + 1, 2):
        if keys[-1 - back] == current:
            count += 1
    return count


def game_result(board: Board) -> Optional[GameResult]:
    """Return how the game has ended, or None if it continues."""
    if not get_legal_moves(board):
        if is_in_check(board, board.turn):
            winner = '0-1' if board.turn == 'w' else '1-0'
            return GameResult(winner, 'checkmate')
        return GameResult('1/2-1/2', 'stalemate')
    if is_fifty_move_draw(board):
        return GameResult('1/2-1/2', 'fifty-move rule')
    if repetition_count(board) >= 3:
        return GameResult('1/2-1/2', 'threefold repetition')
    if is_insufficient_material(board):
        return GameResult('1/2-1/2', 'insufficient material')
    return None
