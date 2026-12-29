"""
board.py — Chess board representation

Board layout:
  Row 0 = rank 8 (black's back rank)
  Row 7 = rank 1 (white's back rank)
  Col 0 = file a, Col 7 = file h

Piece encoding:
  White: P N B R Q K  (uppercase)
  Black: p n b r q k  (lowercase)
  Empty: '.'
"""

from dataclasses import dataclass, field
from typing import Optional, Tuple, List

from zobrist import CASTLE_KEYS, EP_KEYS, PIECE_KEYS, SIDE_KEY, castle_index, compute_hash


# ── FEN parsing helpers ──────────────────────────────────────────────────────

FILES = 'abcdefgh'
RANKS = '87654321'          # RANKS[row] is the rank name of that row


class FenError(ValueError):
    """Raised for a malformed or impossible FEN string."""


def _parse_placement(text: str) -> List[List[str]]:
    rows = text.split('/')
    if len(rows) != 8:
        raise FenError("piece placement must have 8 ranks separated by '/', got %d"
                       % len(rows))
    squares = [['.'] * 8 for _ in range(8)]
    for row, rank_str in enumerate(rows):
        rank = RANKS[row]
        col = 0
        for ch in rank_str:
            if ch in '12345678':
                col += int(ch)
            elif ch in 'PNBRQKpnbrqk':
                if col < 8:
                    squares[row][col] = ch
                col += 1
            else:
                raise FenError("invalid character %r in rank %s" % (ch, rank))
        if col != 8:
            raise FenError("rank %s describes %d squares, expected 8 (%r)"
                           % (rank, col, rank_str))
    flat = [p for r in squares for p in r]
    for king, name in (('K', 'White'), ('k', 'Black')):
        if flat.count(king) != 1:
            raise FenError("%s must have exactly one king, found %d"
                           % (name, flat.count(king)))
    for row in (0, 7):
        if any(p in 'Pp' for p in squares[row]):
            raise FenError("pawns cannot stand on rank %s" % RANKS[row])
    return squares


# Castling letter -> (rights key, row, king piece, rook piece, rook column)
_CASTLING = {
    'K': ('wK', 7, 'K', 'R', 7), 'Q': ('wQ', 7, 'K', 'R', 0),
    'k': ('bK', 0, 'k', 'r', 7), 'q': ('bQ', 0, 'k', 'r', 0),
}


def _parse_castling(text: str, squares) -> dict:
    rights = {'wK': False, 'wQ': False, 'bK': False, 'bQ': False}
    if text == '-':
        return rights
    for ch in text:
        if ch not in _CASTLING:
            raise FenError("invalid castling character %r (use KQkq or '-')" % ch)
        key, row, king, rook, rook_col = _CASTLING[ch]
        if rights[key]:
            raise FenError("castling right %r appears twice" % ch)
        if squares[row][4] != king:
            raise FenError("castling right %r needs the king on e%s" % (ch, RANKS[row]))
        if squares[row][rook_col] != rook:
            raise FenError("castling right %r needs a rook on %s%s"
                           % (ch, FILES[rook_col], RANKS[row]))
        rights[key] = True
    return rights


def _parse_en_passant(text: str, turn: str, squares) -> Optional[Tuple[int, int]]:
    if text == '-':
        return None
    if len(text) != 2 or text[0] not in FILES or text[1] not in '12345678':
        raise FenError("en-passant square must be like 'e3' or '-', got %r" % text)
    expected_rank = '6' if turn == 'w' else '3'
    if text[1] != expected_rank:
        raise FenError("en-passant square %s is impossible with %s to move "
                       "(must be on rank %s)" % (text, 'White' if turn == 'w' else 'Black',
                                                 expected_rank))
    row, col = RANKS.index(text[1]), FILES.index(text[0])
    # The pawn that just double-pushed stands one row beyond the target,
    # and both the target and the square it came from must be empty.
    pawn, pawn_row, origin_row = ('p', row + 1, row - 1) if turn == 'w' \
                                 else ('P', row - 1, row + 1)
    if squares[pawn_row][col] != pawn:
        raise FenError("en-passant square %s has no double-pushed pawn in front of it"
                       % text)
    if squares[row][col] != '.' or squares[origin_row][col] != '.':
        raise FenError("en-passant square %s and the square behind it must be empty"
                       % text)
    return (row, col)


def _parse_counter(text: str, name: str, minimum: int) -> int:
    if not text.isdigit() or int(text) < minimum:
        raise FenError("%s must be an integer >= %d, got %r" % (name, minimum, text))
    return int(text)


def _find_king(squares, color: str) -> Tuple[int, int]:
    king = 'K' if color == 'w' else 'k'
    for r in range(8):
        for c in range(8):
            if squares[r][c] == king:
                return (r, c)
    raise FenError("no %s king" % color)   # unreachable after _parse_placement


class NullPass:
    """A skipped turn, used only inside null-move search.

    It lives on the same history stack as real moves so a timeout can unwind
    it with undo_move. It is not a legal chess move and must not be played
    in a game.
    """

    def __init__(self, board):
        self.prev_en_passant = board.en_passant
        self.prev_halfmove = board.halfmove_clock
        self.prev_hash = board.hash
        self.prev_fullmove = board.fullmove_number


@dataclass(slots=True)
class Move:
    """Represents a single chess move."""
    from_sq: Tuple[int, int]          # (row, col) source square
    to_sq: Tuple[int, int]            # (row, col) destination square
    promotion: Optional[str] = None   # 'Q', 'R', 'B', or 'N' if pawn promotes

    # --- Fields filled in by make_move (needed for undo) ---
    captured: str = '.'
    was_en_passant: bool = False
    was_castling: bool = False
    castling_rook_from: Optional[Tuple[int, int]] = None
    castling_rook_to:   Optional[Tuple[int, int]] = None
    prev_en_passant: Optional[Tuple[int, int]] = None
    prev_castling: Optional[dict] = None
    prev_halfmove: int = 0
    prev_hash: int = 0

    # ── Algebraic notation helpers ───────────────────────────────────────────

    def to_algebraic(self) -> str:
        """Convert to coordinate notation, e.g. 'e2e4' or 'e7e8q'."""
        files = 'abcdefgh'
        ranks = '87654321'
        fr, fc = self.from_sq
        tr, tc = self.to_sq
        s = files[fc] + ranks[fr] + files[tc] + ranks[tr]
        if self.promotion:
            s += self.promotion.lower()
        return s

    @classmethod
    def from_algebraic(cls, notation: str) -> 'Move':
        """Parse coordinate notation like 'e2e4' or 'e7e8q'."""
        notation = notation.strip().lower()
        files = 'abcdefgh'
        ranks = '87654321'
        fc = files.index(notation[0])
        fr = ranks.index(notation[1])
        tc = files.index(notation[2])
        tr = ranks.index(notation[3])
        promotion = notation[4].upper() if len(notation) > 4 else None
        return cls((fr, fc), (tr, tc), promotion)

    def __repr__(self):
        return self.to_algebraic()


class Board:
    """
    Chess board using a simple 8×8 list.

    The board remembers full history so moves can be undone efficiently
    without copying the entire board state.
    """

    STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

    def __init__(self, fen: Optional[str] = None):
        self.squares: List[List[str]] = [['.' for _ in range(8)] for _ in range(8)]
        self.turn: str = 'w'                        # 'w' or 'b'
        self.castling: dict = {}                    # e.g. {'wK': True, 'wQ': True, ...}
        self.en_passant: Optional[Tuple[int,int]] = None  # target square
        self.halfmove_clock: int = 0
        self.fullmove_number: int = 1
        self.history: List[Move] = []
        # Zobrist hash of the current position (see zobrist.py), updated
        # incrementally by make/undo.
        self.hash: int = 0
        # Hash of every position reached, oldest first; keys[-1] is the
        # current position. Used to detect repetitions (see rules.py).
        self.keys: List[int] = []
        # Square of each king, {'w': (row, col), 'b': (row, col)}. Kept up to
        # date by make/undo so check detection need not scan the board.
        self.king_sq: dict = {}

        # Only None means "start position"; an empty string is an invalid FEN.
        self.load_fen(self.STARTING_FEN if fen is None else fen)

    # ── FEN ──────────────────────────────────────────────────────────────────

    def load_fen(self, fen: str):
        """
        Set up the position from a FEN string, or raise FenError.

        Accepts the standard six fields. The two move counters may be left
        out (as in EPD and many puzzle sites); they then default to
        halfmove clock 0 and fullmove number 1. Everything is validated
        before the board is touched, so a rejected FEN leaves the current
        position unchanged.
        """
        if not isinstance(fen, str):
            raise FenError("FEN must be a string, got %s" % type(fen).__name__)
        parts = fen.split()
        if len(parts) not in (4, 5, 6):
            raise FenError("expected 6 space-separated fields (or 4 without the "
                           "move counters), got %d: %r" % (len(parts), fen))

        squares = _parse_placement(parts[0])

        # 2. Active colour
        turn = parts[1]
        if turn not in ('w', 'b'):
            raise FenError("side to move must be 'w' or 'b', got %r" % turn)

        castling = _parse_castling(parts[2], squares)
        en_passant = _parse_en_passant(parts[3], turn, squares)

        # 5. Clocks (optional)
        halfmove = _parse_counter(parts[4], "halfmove clock", 0) if len(parts) > 4 else 0
        fullmove = _parse_counter(parts[5], "fullmove number", 1) if len(parts) > 5 else 1

        # The side that just moved cannot have left its own king in check.
        # (Imported here because moves.py imports this module.)
        from moves import is_attacked
        probe = Board.__new__(Board)
        probe.squares = squares
        mover = 'b' if turn == 'w' else 'w'
        king_sq = _find_king(squares, mover)
        if is_attacked(probe, king_sq, turn):
            raise FenError("%s is not to move but is in check, which is impossible"
                           % ('White' if mover == 'w' else 'Black'))

        self.squares         = squares
        self.turn            = turn
        self.castling        = castling
        self.en_passant      = en_passant
        self.halfmove_clock  = halfmove
        self.fullmove_number = fullmove
        self.king_sq         = {'w': _find_king(squares, 'w'), 'b': _find_king(squares, 'b')}

        # A new position starts a new game record.
        self.history = []
        self.hash = compute_hash(self)
        self.keys = [self.hash]

    def ep_square_for_key(self) -> Optional[Tuple[int, int]]:
        """
        The en-passant square if it matters for position identity, else None.

        Under FIDE rules two positions are the same when the same pieces
        stand on the same squares, the same side is to move, and the same
        castling and en-passant captures are possible. So the en-passant
        square only counts when a pawn of the side to move stands beside the
        double-pushed pawn. This is a slight over-approximation (the capture
        could still be illegal because of a pin), which can only make two
        equal positions look different, never invent a repetition.
        """
        if self.en_passant is None:
            return None
        r, c = self.en_passant
        pawn, pr = ('P', r + 1) if self.turn == 'w' else ('p', r - 1)
        row = self.squares[pr]
        if (c > 0 and row[c - 1] == pawn) or (c < 7 and row[c + 1] == pawn):
            return self.en_passant
        return None

    def position_key(self) -> tuple:
        """
        Readable identity of the position for repetition purposes: the
        same information the Zobrist hash encodes (see ep_square_for_key).
        Kept as the reference definition for tests; the engine uses self.hash.
        """
        return (''.join(map(''.join, self.squares)), self.turn,
                self.castling['wK'], self.castling['wQ'],
                self.castling['bK'], self.castling['bQ'], self.ep_square_for_key())

    def to_fen(self) -> str:
        """Export current position as a FEN string."""
        rows = []
        for row in self.squares:
            empty, rank_str = 0, ''
            for sq in row:
                if sq == '.':
                    empty += 1
                else:
                    if empty: rank_str += str(empty); empty = 0
                    rank_str += sq
            if empty: rank_str += str(empty)
            rows.append(rank_str)

        cs = (('K' if self.castling['wK'] else '') +
              ('Q' if self.castling['wQ'] else '') +
              ('k' if self.castling['bK'] else '') +
              ('q' if self.castling['bQ'] else '')) or '-'

        if self.en_passant:
            files, ranks = 'abcdefgh', '87654321'
            r, c = self.en_passant
            ep = files[c] + ranks[r]
        else:
            ep = '-'

        return f"{'/'.join(rows)} {self.turn} {cs} {ep} {self.halfmove_clock} {self.fullmove_number}"

    # ── Convenience helpers ───────────────────────────────────────────────────

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < 8 and 0 <= c < 8

    def color(self, piece: str) -> Optional[str]:
        """Return 'w', 'b', or None for an empty square."""
        if piece.isupper() and piece != '.': return 'w'
        if piece.islower(): return 'b'
        return None

    def opponent(self) -> str:
        return 'b' if self.turn == 'w' else 'w'

    # ── Make / Undo ───────────────────────────────────────────────────────────

    def make_move(self, move: Move, record_key: bool = True):
        """
        Apply a move, saving enough info to undo it later.

        record_key=False leaves the move out of the repetition history
        (board.keys). The legality filter uses this for its make-check-undo
        probes, which are undone immediately and never become part of the
        game or search line. Such a probe must be undone before any other
        move is made.
        """
        fr, fc = move.from_sq
        tr, tc = move.to_sq
        piece   = self.squares[fr][fc]

        # Save state needed for undo
        move.captured        = self.squares[tr][tc]
        move.prev_en_passant = self.en_passant
        move.prev_castling   = dict(self.castling)
        move.prev_halfmove   = self.halfmove_clock
        move.prev_hash       = self.hash
        move.was_en_passant  = False    # reset: a Move object may be made again
        move.was_castling    = False

        # Zobrist update, part 1: XOR out the old castling rights and
        # en-passant state and the moving piece on its old square.
        h = self.hash ^ CASTLE_KEYS[castle_index(self.castling)] ^ PIECE_KEYS[piece][fr][fc]
        old_ep = self.ep_square_for_key()
        if old_ep is not None:
            h ^= EP_KEYS[old_ep[1]]
        if move.captured != '.':
            h ^= PIECE_KEYS[move.captured][tr][tc]

        # Halfmove clock resets on pawn moves and captures
        self.halfmove_clock = 0 if (piece.upper() == 'P' or move.captured != '.') \
                              else self.halfmove_clock + 1

        # En-passant capture — remove the captured pawn
        if piece.upper() == 'P' and self.en_passant == (tr, tc):
            move.was_en_passant = True
            h ^= PIECE_KEYS[self.squares[fr][tc]][fr][tc]
            self.squares[fr][tc] = '.'  # The captured pawn sits on the mover's rank

        # Set new en-passant target (double pawn push)
        if piece.upper() == 'P' and abs(tr - fr) == 2:
            self.en_passant = ((fr + tr) // 2, fc)
        else:
            self.en_passant = None

        # Castling — move the rook too
        if piece.upper() == 'K' and abs(tc - fc) == 2:
            move.was_castling = True
            rook_col_from = 7 if tc > fc else 0
            rook_col_to   = 5 if tc > fc else 3
            move.castling_rook_from = (fr, rook_col_from)
            move.castling_rook_to   = (fr, rook_col_to)
            rook = self.squares[fr][rook_col_from]
            h ^= PIECE_KEYS[rook][fr][rook_col_from] ^ PIECE_KEYS[rook][fr][rook_col_to]
            self.squares[fr][rook_col_to]   = rook
            self.squares[fr][rook_col_from] = '.'

        # Place piece (handle promotion)
        landing = move.promotion if move.promotion else piece
        if move.promotion and self.turn == 'b':
            landing = landing.lower()
        self.squares[tr][tc] = landing
        h ^= PIECE_KEYS[landing][tr][tc]
        if piece == 'K' or piece == 'k':
            self.king_sq[self.turn] = (tr, tc)
        self.squares[fr][fc] = '.'

        # Update castling rights whenever king or rook moves/is captured
        if piece == 'K': self.castling['wK'] = self.castling['wQ'] = False
        if piece == 'k': self.castling['bK'] = self.castling['bQ'] = False
        for sq_key, right in [((7,7),'wK'),((7,0),'wQ'),((0,7),'bK'),((0,0),'bQ')]:
            if (fr,fc) == sq_key or (tr,tc) == sq_key:
                self.castling[right] = False

        if self.turn == 'b':
            self.fullmove_number += 1
        self.turn = self.opponent()

        # Zobrist update, part 2: XOR in the new rights, side and en passant.
        h ^= CASTLE_KEYS[castle_index(self.castling)] ^ SIDE_KEY
        new_ep = self.ep_square_for_key()
        if new_ep is not None:
            h ^= EP_KEYS[new_ep[1]]
        self.hash = h

        self.history.append(move)
        if record_key:
            self.keys.append(h)

    def make_null(self):
        """Give the opponent the move without moving a piece.

        Castling rights stay put. The en-passant target is cleared, the
        halfmove clock advances, and the hash follows those changes.
        """
        saved = NullPass(self)
        h = self.hash ^ SIDE_KEY
        old_ep = self.ep_square_for_key()
        if old_ep is not None:
            h ^= EP_KEYS[old_ep[1]]
        self.en_passant = None
        self.halfmove_clock += 1
        if self.turn == 'b':
            self.fullmove_number += 1
        self.turn = self.opponent()
        self.hash = h
        self.history.append(saved)
        self.keys.append(h)

    def undo_move(self):
        """Restore the board to its state before the last move."""
        if not self.history:
            return
        move = self.history.pop()
        # keys holds one entry per recorded position: len(history) + 1 when
        # every move was recorded. An unrecorded probe added no key.
        if len(self.keys) > len(self.history) + 1:
            self.keys.pop()
        if isinstance(move, NullPass):
            self.turn = self.opponent()
            self.en_passant = move.prev_en_passant
            self.halfmove_clock = move.prev_halfmove
            self.hash = move.prev_hash
            self.fullmove_number = move.prev_fullmove
            return
        self.turn = self.opponent()      # switch back

        fr, fc = move.from_sq
        tr, tc = move.to_sq

        # The piece that moved (undo promotion → restore pawn)
        if move.promotion:
            piece = 'P' if self.turn == 'w' else 'p'
        else:
            piece = self.squares[tr][tc]

        self.squares[fr][fc] = piece
        if piece == 'K' or piece == 'k':
            self.king_sq[self.turn] = (fr, fc)

        # Restore captured square
        self.squares[tr][tc] = '.' if move.was_en_passant else move.captured

        # Restore en-passant captured pawn
        if move.was_en_passant:
            self.squares[fr][tc] = 'p' if self.turn == 'w' else 'P'

        # Restore castled rook
        if move.was_castling:
            rf, rfc = move.castling_rook_from
            rt, rtc = move.castling_rook_to
            self.squares[rf][rfc] = self.squares[rt][rtc]
            self.squares[rt][rtc] = '.'

        # Restore saved state
        self.en_passant      = move.prev_en_passant
        self.castling        = move.prev_castling
        self.halfmove_clock  = move.prev_halfmove
        self.hash            = move.prev_hash
        if self.turn == 'b':
            self.fullmove_number -= 1

    # ── Display ──────────────────────────────────────────────────────────────

    def display(self, perspective: str = 'w'):
        """Pretty-print the board using Unicode chess symbols."""
        SYMBOLS = {
            'P':'♙','N':'♘','B':'♗','R':'♖','Q':'♕','K':'♔',
            'p':'♟','n':'♞','b':'♝','r':'♜','q':'♛','k':'♚',
            '.':'·',
        }
        print()
        row_range = range(8)       if perspective == 'w' else range(7,-1,-1)
        col_range = range(8)       if perspective == 'w' else range(7,-1,-1)
        ranks = '87654321'
        for row in row_range:
            line = f"  {ranks[row]} "
            for col in col_range:
                line += SYMBOLS.get(self.squares[row][col], '?') + ' '
            print(line)
        files_label = '    a b c d e f g h' if perspective == 'w' \
                      else '    h g f e d c b a'
        print(files_label)
        turn_str = 'White' if self.turn == 'w' else 'Black'
        print(f"\n     {turn_str} to move\n")
