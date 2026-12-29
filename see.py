"""see.py — Static exchange evaluation

SEE estimates the material a capture wins or loses if both sides keep
recapturing on the same square with their least valuable attacker, and
stop when continuing would lose material.

The implementation is deliberately simple: it uses the existing attack
tables, then make/undo so discovered attacks (x-rays) appear naturally.
It is not a full legal-move search: pinned recaptures may be counted.
That is acceptable for move ordering and for pruning clearly losing
captures in quiescence; the main search still plays only legal moves.

Returns centipawns from the point of view of the side making `move`.
Positive means the capture is expected to win material.
"""

from board import Board, Move
from evaluate import PIECE_VALUES
from moves import (DIAGONAL_RAYS, KING_TARGETS, KNIGHT_TARGETS, STRAIGHT_RAYS,
                   is_in_check)


def _attackers(board: Board, sq, color):
    """Squares of `color` pieces that attack `sq`, cheapest first."""
    row, col = sq
    squares = board.squares
    found = []
    if color == "w":
        pawn, knight, bishop, rook, queen, king = "P", "N", "B", "R", "Q", "K"
        pawn_row = row + 1
    else:
        pawn, knight, bishop, rook, queen, king = "p", "n", "b", "r", "q", "k"
        pawn_row = row - 1

    if 0 <= pawn_row < 8:
        for dc in (-1, 1):
            c = col + dc
            if 0 <= c < 8 and squares[pawn_row][c] == pawn:
                found.append((PIECE_VALUES["P"], (pawn_row, c)))
    for r, c in KNIGHT_TARGETS[row][col]:
        if squares[r][c] == knight:
            found.append((PIECE_VALUES["N"], (r, c)))
    for r, c in KING_TARGETS[row][col]:
        if squares[r][c] == king:
            found.append((PIECE_VALUES["K"], (r, c)))
    for rays, slider in ((DIAGONAL_RAYS[row][col], bishop),
                         (STRAIGHT_RAYS[row][col], rook)):
        for ray in rays:
            for r, c in ray:
                piece = squares[r][c]
                if piece == ".":
                    continue
                if piece == slider or piece == queen:
                    found.append((PIECE_VALUES[piece.upper()], (r, c)))
                break
    found.sort()
    return found


def _captured_value(board: Board, move: Move) -> int:
    tr, tc = move.to_sq
    victim = board.squares[tr][tc]
    if victim != ".":
        value = PIECE_VALUES[victim.upper()]
    elif (board.en_passant == (tr, tc)
          and board.squares[move.from_sq[0]][move.from_sq[1]] in "Pp"):
        value = PIECE_VALUES["P"]
    else:
        value = 0
    if move.promotion:
        value += PIECE_VALUES[move.promotion] - PIECE_VALUES["P"]
    return value


def _see_square(board: Board, sq, gain_so_far: int) -> int:
    """Best recapture sequence on `sq` for the side to move, or 0 to stop."""
    attackers = _attackers(board, sq, board.turn)
    side = board.turn
    for _, frm in attackers:
        mover = board.squares[frm[0]][frm[1]]
        captured = board.squares[sq[0]][sq[1]]
        promo = None
        if mover.upper() == "P" and sq[0] in (0, 7):
            promo = "Q"
        recapture = Move(frm, sq, promotion=promo)
        board.make_move(recapture, record_key=False)
        # A king may recapture only onto an undefended square.
        if mover.upper() == "K" and is_in_check(board, side):
            board.undo_move()
            continue
        value = PIECE_VALUES[captured.upper()] if captured != "." else 0
        if promo:
            value += PIECE_VALUES["Q"] - PIECE_VALUES["P"]
        reply = _see_square(board, sq, value)
        board.undo_move()
        # Stand pat on the recapture: taking is optional.
        return max(0, value - reply)
    return 0


def see(board: Board, move: Move) -> int:
    """SEE score of `move` in centipawns, side-to-move view."""
    gain = _captured_value(board, move)
    board.make_move(move, record_key=False)
    reply = _see_square(board, move.to_sq, gain)
    board.undo_move()
    return gain - reply
