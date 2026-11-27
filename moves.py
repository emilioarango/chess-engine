"""
moves.py — Move generation

Two-phase approach:
  1. Pseudo-legal moves: what pieces can physically do, ignoring check.
  2. Legal moves: filter pseudo-legal moves that leave the king in check.

We also provide `is_attacked`, a direct attack-detection function that
does NOT recurse through move generation, which keeps things simple and fast.
"""

from board import Board, Move
from typing import List, Tuple, Optional


# ── Precomputed geometry ─────────────────────────────────────────────────────
# Where each piece type could go from each square on an empty board, worked
# out once at import. Lookups replace the bounds checks that used to run on
# every step of every ray (in_bounds alone was ~10% of search time).
#   KNIGHT_TARGETS[r][c]   squares a knight on (r, c) attacks
#   KING_TARGETS[r][c]     squares a king on (r, c) attacks
#   DIAGONAL_RAYS[r][c]    4 rays (lists of squares, nearest first)
#   STRAIGHT_RAYS[r][c]    4 rays along the rank and file

KNIGHT_STEPS   = ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1))
KING_STEPS     = ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1))
DIAGONAL_DIRS  = ((-1,-1),(-1,1),(1,-1),(1,1))
STRAIGHT_DIRS  = ((-1,0),(1,0),(0,-1),(0,1))


def _on_board(r, c):
    return 0 <= r < 8 and 0 <= c < 8


def _targets(steps):
    return [[[(r + dr, c + dc) for dr, dc in steps if _on_board(r + dr, c + dc)]
             for c in range(8)] for r in range(8)]


def _rays(directions):
    table = []
    for r in range(8):
        row = []
        for c in range(8):
            rays = []
            for dr, dc in directions:
                ray, nr, nc = [], r + dr, c + dc
                while _on_board(nr, nc):
                    ray.append((nr, nc))
                    nr += dr; nc += dc
                if ray:
                    rays.append(ray)
            row.append(rays)
        table.append(row)
    return table


KNIGHT_TARGETS = _targets(KNIGHT_STEPS)
KING_TARGETS   = _targets(KING_STEPS)
DIAGONAL_RAYS  = _rays(DIAGONAL_DIRS)
STRAIGHT_RAYS  = _rays(STRAIGHT_DIRS)


# ── Attack detection (no recursion) ──────────────────────────────────────────

def is_attacked(board: Board, sq: Tuple[int, int], by_color: str) -> bool:
    """
    Return True if `sq` is attacked by any piece of `by_color`.

    Works backwards from the target square: a knight attacks sq exactly when
    sq is a knight's jump away from it, a bishop when it sits first on a
    diagonal ray from sq, and so on. No move generation, no recursion.
    """
    row, col = sq
    squares = board.squares
    if by_color == 'w':
        pawn, knight, bishop, rook, queen, king = 'P', 'N', 'B', 'R', 'Q', 'K'
        pawn_row = row + 1          # a white pawn attacks diagonally upward
    else:
        pawn, knight, bishop, rook, queen, king = 'p', 'n', 'b', 'r', 'q', 'k'
        pawn_row = row - 1

    # Pawns
    if 0 <= pawn_row < 8:
        if col > 0 and squares[pawn_row][col - 1] == pawn:
            return True
        if col < 7 and squares[pawn_row][col + 1] == pawn:
            return True

    # Knights
    for r, c in KNIGHT_TARGETS[row][col]:
        if squares[r][c] == knight:
            return True

    # Bishops / queens: the first piece met along each diagonal ray decides.
    for ray in DIAGONAL_RAYS[row][col]:
        for r, c in ray:
            p = squares[r][c]
            if p != '.':
                if p == bishop or p == queen:
                    return True
                break

    # Rooks / queens along ranks and files.
    for ray in STRAIGHT_RAYS[row][col]:
        for r, c in ray:
            p = squares[r][c]
            if p != '.':
                if p == rook or p == queen:
                    return True
                break

    # King
    for r, c in KING_TARGETS[row][col]:
        if squares[r][c] == king:
            return True

    return False


def is_in_check(board: Board, color: str) -> bool:
    """Return True if `color`'s king is currently in check."""
    attacker = 'b' if color == 'w' else 'w'
    return is_attacked(board, board.king_sq[color], attacker)


def _king_in_check(board: Board) -> bool:
    """Check if the side that just moved left their king in check."""
    # After make_move, board.turn has already flipped to the opponent, so the
    # player who just moved is board.opponent() and board.turn is the attacker.
    return is_attacked(board, board.king_sq[board.opponent()], board.turn)


# ── Legal move generation ─────────────────────────────────────────────────────

def get_legal_moves(board: Board) -> List[Move]:
    """
    Generate all legal moves for the side to move.
    Filters pseudo-legal moves that leave the king in check.
    """
    legal = []
    for move in _pseudo_legal_moves(board):
        board.make_move(move, record_key=False)   # probe: undone at once
        if not _king_in_check(board):
            legal.append(move)
        board.undo_move()
    return legal


def has_legal_move(board: Board) -> bool:
    """
    True if the side to move has at least one legal move.

    Same answer as bool(get_legal_moves(board)) but stops at the first legal
    move found. Leaf nodes of the search only need this yes/no answer (to
    tell checkmate and stalemate from a normal position), and in a typical
    position the very first pseudo-legal move is legal.
    """
    for move in _pseudo_legal_moves(board):
        board.make_move(move, record_key=False)   # probe: undone at once
        legal = not _king_in_check(board)
        board.undo_move()
        if legal:
            return True
    return False


def is_checkmate(board: Board) -> bool:
    return is_in_check(board, board.turn) and not get_legal_moves(board)


def is_stalemate(board: Board) -> bool:
    return not is_in_check(board, board.turn) and not get_legal_moves(board)


# ── Pseudo-legal move generators ─────────────────────────────────────────────

def _pseudo_legal_moves(board: Board) -> List[Move]:
    """All moves the current side can make, ignoring whether they leave king in check."""
    moves: List[Move] = []
    for row in range(8):
        for col in range(8):
            piece = board.squares[row][col]
            if piece == '.' or board.color(piece) != board.turn:
                continue
            sq = (row, col)
            t  = piece.upper()
            if   t == 'P': moves.extend(_pawn_moves(board, sq))
            elif t == 'N': moves.extend(_knight_moves(board, sq))
            elif t == 'B': moves.extend(_bishop_moves(board, sq))
            elif t == 'R': moves.extend(_rook_moves(board, sq))
            elif t == 'Q': moves.extend(_queen_moves(board, sq))
            elif t == 'K': moves.extend(_king_moves(board, sq))
    return moves


def _pawn_moves(board: Board, sq: Tuple[int,int]) -> List[Move]:
    moves: List[Move] = []
    row, col = sq
    piece = board.squares[row][col]
    white     = piece.isupper()
    direction = -1 if white else 1          # white moves toward row 0
    start_row = 6  if white else 1
    promo_row = 0  if white else 7

    # One square forward
    nr = row + direction
    if board.in_bounds(nr, col) and board.squares[nr][col] == '.':
        if nr == promo_row:
            for p in ('Q','R','B','N'):
                moves.append(Move(sq, (nr, col), promotion=p))
        else:
            moves.append(Move(sq, (nr, col)))
            # Two squares from starting rank
            if row == start_row:
                nr2 = row + 2 * direction
                if board.squares[nr2][col] == '.':
                    moves.append(Move(sq, (nr2, col)))

    # Diagonal captures (including en-passant)
    for dc in (-1, 1):
        nc = col + dc
        if not board.in_bounds(nr, nc):
            continue
        target = board.squares[nr][nc]
        enemy  = (white and board.color(target) == 'b') or \
                 (not white and board.color(target) == 'w')
        ep     = (nr, nc) == board.en_passant

        if enemy or ep:
            if nr == promo_row:
                for p in ('Q','R','B','N'):
                    moves.append(Move(sq, (nr, nc), promotion=p))
            else:
                moves.append(Move(sq, (nr, nc)))

    return moves


def _knight_moves(board: Board, sq: Tuple[int,int]) -> List[Move]:
    moves: List[Move] = []
    row, col = sq
    for dr, dc in ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)):
        nr, nc = row + dr, col + dc
        if board.in_bounds(nr, nc) and board.color(board.squares[nr][nc]) != board.turn:
            moves.append(Move(sq, (nr, nc)))
    return moves


def _slide(board: Board, sq: Tuple[int,int], directions) -> List[Move]:
    """Generate sliding moves (bishop / rook / queen)."""
    moves: List[Move] = []
    row, col = sq
    for dr, dc in directions:
        nr, nc = row + dr, col + dc
        while board.in_bounds(nr, nc):
            target = board.squares[nr][nc]
            if target == '.':
                moves.append(Move(sq, (nr, nc)))
            elif board.color(target) != board.turn:   # enemy — capture and stop
                moves.append(Move(sq, (nr, nc)))
                break
            else:                                      # friendly — blocked
                break
            nr += dr; nc += dc
    return moves


def _bishop_moves(board: Board, sq): return _slide(board, sq, ((-1,-1),(-1,1),(1,-1),(1,1)))
def _rook_moves  (board: Board, sq): return _slide(board, sq, ((-1,0),(1,0),(0,-1),(0,1)))
def _queen_moves (board: Board, sq): return _slide(board, sq, ((-1,-1),(-1,1),(1,-1),(1,1),(-1,0),(1,0),(0,-1),(0,1)))


def _king_moves(board: Board, sq: Tuple[int,int]) -> List[Move]:
    moves: List[Move] = []
    row, col = sq

    # Normal one-square moves
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == dc == 0: continue
            nr, nc = row + dr, col + dc
            if board.in_bounds(nr, nc) and board.color(board.squares[nr][nc]) != board.turn:
                moves.append(Move(sq, (nr, nc)))

    # Castling
    # The king must not be in check, and must not pass through an attacked square.
    # We use is_attacked() directly to avoid any recursion.
    attacker = board.opponent()

    if board.turn == 'w' and (row, col) == (7, 4):
        # Kingside: e1-g1, rook on h1
        if (board.castling.get('wK') and
                board.squares[7][5] == '.' and board.squares[7][6] == '.' and
                not is_attacked(board, (7,4), attacker) and
                not is_attacked(board, (7,5), attacker)):
            moves.append(Move(sq, (7, 6)))
        # Queenside: e1-c1, rook on a1
        if (board.castling.get('wQ') and
                board.squares[7][1] == '.' and board.squares[7][2] == '.' and
                board.squares[7][3] == '.' and
                not is_attacked(board, (7,4), attacker) and
                not is_attacked(board, (7,3), attacker)):
            moves.append(Move(sq, (7, 2)))

    elif board.turn == 'b' and (row, col) == (0, 4):
        # Kingside: e8-g8
        if (board.castling.get('bK') and
                board.squares[0][5] == '.' and board.squares[0][6] == '.' and
                not is_attacked(board, (0,4), attacker) and
                not is_attacked(board, (0,5), attacker)):
            moves.append(Move(sq, (0, 6)))
        # Queenside: e8-c8
        if (board.castling.get('bQ') and
                board.squares[0][1] == '.' and board.squares[0][2] == '.' and
                board.squares[0][3] == '.' and
                not is_attacked(board, (0,4), attacker) and
                not is_attacked(board, (0,3), attacker)):
            moves.append(Move(sq, (0, 2)))

    return moves
