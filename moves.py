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


def get_legal_captures(board: Board) -> List[Move]:
    """
    Legal captures (including en passant) and all promotions.

    These are the "noisy" moves quiescence search looks at. Quiet
    under-promotions are included: a knight promotion can be the only
    way to avoid stalemate or to give check, and leaving them out is a
    correctness gap even if they are rare.
    """
    # Captures and promotions are produced directly, in the same order the
    # full pseudo-legal list would yield them after dropping quiet moves.
    # Quiescence calls this at almost every leaf, so skipping the quiet
    # moves avoids most of the allocation.
    legal = []
    for move in _pseudo_legal_captures(board):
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
    position the very first pseudo-legal move is legal. Pseudo-legal moves
    are produced one at a time so the rest of the list is never built.
    """
    for move in _iter_pseudo_legal_moves(board):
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

WHITE_PIECES = frozenset('PNBRQK')
BLACK_PIECES = frozenset('pnbrqk')


def _pseudo_legal_moves(board: Board) -> List[Move]:
    """All moves the current side can make, ignoring whether they leave king in check.

    Squares are scanned a8..h1 and each piece's targets are produced in a
    fixed order. The order matters: move ordering sorts with a stable sort,
    so it decides ties, and changing it would change the search.
    """
    return list(_iter_pseudo_legal_moves(board))


def _iter_pseudo_legal_moves(board: Board):
    """Yield pseudo-legal moves in the same order as `_pseudo_legal_moves`."""
    own = WHITE_PIECES if board.turn == 'w' else BLACK_PIECES
    squares = board.squares
    for row in range(8):
        for col in range(8):
            piece = squares[row][col]
            if piece not in own:
                continue
            sq = (row, col)
            t  = piece.upper()
            moves: List[Move] = []
            if   t == 'P': _pawn_moves(board, sq, moves)
            elif t == 'N': _step_moves(squares, sq, KNIGHT_TARGETS[row][col], own, moves)
            elif t == 'B': _slide(squares, sq, DIAGONAL_RAYS[row][col], own, moves)
            elif t == 'R': _slide(squares, sq, STRAIGHT_RAYS[row][col], own, moves)
            elif t == 'Q':
                _slide(squares, sq, DIAGONAL_RAYS[row][col], own, moves)
                _slide(squares, sq, STRAIGHT_RAYS[row][col], own, moves)
            elif t == 'K': _king_moves(board, sq, own, moves)
            yield from moves


def _pseudo_legal_captures(board: Board) -> List[Move]:
    """Pseudo-legal captures, en passant, and promotions, in movegen order.

    The order matches filtering `_pseudo_legal_moves` down to noisy moves.
    Quiescence move ordering is a stable sort, so that order decides ties.
    """
    own = WHITE_PIECES if board.turn == 'w' else BLACK_PIECES
    enemy = BLACK_PIECES if board.turn == 'w' else WHITE_PIECES
    squares = board.squares
    moves: List[Move] = []
    for row in range(8):
        for col in range(8):
            piece = squares[row][col]
            if piece not in own:
                continue
            sq = (row, col)
            t = piece.upper()
            if t == 'P':
                _pawn_captures(board, sq, moves)
            elif t == 'N':
                _capture_steps(squares, sq, KNIGHT_TARGETS[row][col], enemy, moves)
            elif t == 'B':
                _slide_captures(squares, sq, DIAGONAL_RAYS[row][col], own, enemy, moves)
            elif t == 'R':
                _slide_captures(squares, sq, STRAIGHT_RAYS[row][col], own, enemy, moves)
            elif t == 'Q':
                _slide_captures(squares, sq, DIAGONAL_RAYS[row][col], own, enemy, moves)
                _slide_captures(squares, sq, STRAIGHT_RAYS[row][col], own, enemy, moves)
            elif t == 'K':
                _capture_steps(squares, sq, KING_TARGETS[row][col], enemy, moves)
    return moves


def _pawn_captures(board: Board, sq: Tuple[int, int], moves: List[Move]):
    """Pawn promotions and captures, in the same order as `_pawn_moves`."""
    row, col = sq
    squares = board.squares
    white = squares[row][col] == 'P'
    direction = -1 if white else 1
    promo_row = 0 if white else 7
    enemies = BLACK_PIECES if white else WHITE_PIECES
    nr = row + direction
    # Quiet promotions come before captures in the full generator.
    if squares[nr][col] == '.' and nr == promo_row:
        for p in ('Q', 'R', 'B', 'N'):
            moves.append(Move(sq, (nr, col), promotion=p))
    for nc in (col - 1, col + 1):
        if not 0 <= nc < 8:
            continue
        if squares[nr][nc] in enemies or (nr, nc) == board.en_passant:
            if nr == promo_row:
                for p in ('Q', 'R', 'B', 'N'):
                    moves.append(Move(sq, (nr, nc), promotion=p))
            else:
                moves.append(Move(sq, (nr, nc)))


def _capture_steps(squares, sq, targets, enemy, moves: List[Move]):
    """Knight or king captures: targets occupied by an enemy piece."""
    for r, c in targets:
        if squares[r][c] in enemy:
            moves.append(Move(sq, (r, c)))


def _slide_captures(squares, sq, rays, own, enemy, moves: List[Move]):
    """Sliding captures: the first occupied square on each ray, if enemy."""
    for ray in rays:
        for r, c in ray:
            target = squares[r][c]
            if target == '.':
                continue
            if target in enemy:
                moves.append(Move(sq, (r, c)))
            break


def _pawn_moves(board: Board, sq: Tuple[int,int], moves: List[Move]):
    row, col = sq
    squares = board.squares
    white     = squares[row][col] == 'P'
    direction = -1 if white else 1          # white moves toward row 0
    start_row = 6  if white else 1
    promo_row = 0  if white else 7
    enemies   = BLACK_PIECES if white else WHITE_PIECES

    # One square forward. (A pawn is never on its promotion row, so nr is
    # always on the board.)
    nr = row + direction
    if squares[nr][col] == '.':
        if nr == promo_row:
            for p in ('Q','R','B','N'):
                moves.append(Move(sq, (nr, col), promotion=p))
        else:
            moves.append(Move(sq, (nr, col)))
            # Two squares from starting rank
            if row == start_row:
                nr2 = row + 2 * direction
                if squares[nr2][col] == '.':
                    moves.append(Move(sq, (nr2, col)))

    # Diagonal captures (including en-passant)
    for nc in (col - 1, col + 1):
        if not 0 <= nc < 8:
            continue
        if squares[nr][nc] in enemies or (nr, nc) == board.en_passant:
            if nr == promo_row:
                for p in ('Q','R','B','N'):
                    moves.append(Move(sq, (nr, nc), promotion=p))
            else:
                moves.append(Move(sq, (nr, nc)))


def _step_moves(squares, sq, targets, own, moves: List[Move]):
    """Knight or king steps: any target square not holding one of our pieces."""
    for r, c in targets:
        if squares[r][c] not in own:
            moves.append(Move(sq, (r, c)))


def _slide(squares, sq, rays, own, moves: List[Move]):
    """Sliding moves (bishop / rook / queen) along precomputed rays."""
    for ray in rays:
        for r, c in ray:
            target = squares[r][c]
            if target == '.':
                moves.append(Move(sq, (r, c)))
            elif target in own:                        # friendly — blocked
                break
            else:                                      # enemy — capture and stop
                moves.append(Move(sq, (r, c)))
                break


def _king_moves(board: Board, sq: Tuple[int,int], own, moves: List[Move]):
    row, col = sq

    # Normal one-square moves
    _step_moves(board.squares, sq, KING_TARGETS[row][col], own, moves)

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

