"""
evaluate.py — Position evaluation

Returns a score in centipawns (100 = 1 pawn advantage):
  Positive  →  White is better
  Negative  →  Black is better

Components:
  1. Material: how many pieces each side has (and their values)
  2. Piece-square tables: bonuses for pieces on good squares
     (e.g. a knight in the centre is worth more than one on the edge)

Tapered evaluation
  What a good square is changes during the game. In the middlegame the
  king must hide behind its pawns; in the endgame, with few pieces left to
  attack it, it becomes a strong piece that belongs in the centre. So every
  term is scored twice, as a middlegame (mg) and an endgame (eg) value,
  and the two are blended by the game phase:

      phase = remaining non-pawn material, weighted N=1 B=1 R=2 Q=4
              (24 at the start, 0 with only kings and pawns)
      score = (mg * phase + eg * (24 - phase)) / 24

  Blending, rather than switching tables at some threshold, avoids a
  sudden jump in the score when one more piece is traded.

All weights are named constants in the WEIGHTS section below.
"""

from board import Board
from moves import DIAGONAL_RAYS, KNIGHT_TARGETS, STRAIGHT_RAYS

# ═════════════════════════════════════════════════════════════════════════════
# WEIGHTS: every tunable number in the evaluation lives in this section.
# ═════════════════════════════════════════════════════════════════════════════

# ── Piece values (centipawns) ─────────────────────────────────────────────────

PIECE_VALUES = {
    'P': 100,
    'N': 320,
    'B': 330,   # Bishop slightly > Knight in open positions
    'R': 500,
    'Q': 900,
    'K': 20_000,
}

# ── Piece-square tables ───────────────────────────────────────────────────────
# Values are from White's perspective.
# Row 0 = rank 8 (black side), Row 7 = rank 1 (white side).
# For black pieces, we mirror the table vertically (row → 7-row).

PAWN_TABLE = [
    [  0,   0,   0,   0,   0,   0,   0,   0],
    [ 50,  50,  50,  50,  50,  50,  50,  50],
    [ 10,  10,  20,  30,  30,  20,  10,  10],
    [  5,   5,  10,  25,  25,  10,   5,   5],
    [  0,   0,   0,  20,  20,   0,   0,   0],
    [  5,  -5, -10,   0,   0, -10,  -5,   5],
    [  5,  10,  10, -20, -20,  10,  10,   5],
    [  0,   0,   0,   0,   0,   0,   0,   0],
]

KNIGHT_TABLE = [
    [-50, -40, -30, -30, -30, -30, -40, -50],
    [-40, -20,   0,   0,   0,   0, -20, -40],
    [-30,   0,  10,  15,  15,  10,   0, -30],
    [-30,   5,  15,  20,  20,  15,   5, -30],
    [-30,   0,  15,  20,  20,  15,   0, -30],
    [-30,   5,  10,  15,  15,  10,   5, -30],
    [-40, -20,   0,   5,   5,   0, -20, -40],
    [-50, -40, -30, -30, -30, -30, -40, -50],
]

BISHOP_TABLE = [
    [-20, -10, -10, -10, -10, -10, -10, -20],
    [-10,   0,   0,   0,   0,   0,   0, -10],
    [-10,   0,   5,  10,  10,   5,   0, -10],
    [-10,   5,   5,  10,  10,   5,   5, -10],
    [-10,   0,  10,  10,  10,  10,   0, -10],
    [-10,  10,  10,  10,  10,  10,  10, -10],
    [-10,   5,   0,   0,   0,   0,   5, -10],
    [-20, -10, -10, -10, -10, -10, -10, -20],
]

ROOK_TABLE = [
    [  0,   0,   0,   0,   0,   0,   0,   0],
    [  5,  10,  10,  10,  10,  10,  10,   5],
    [ -5,   0,   0,   0,   0,   0,   0,  -5],
    [ -5,   0,   0,   0,   0,   0,   0,  -5],
    [ -5,   0,   0,   0,   0,   0,   0,  -5],
    [ -5,   0,   0,   0,   0,   0,   0,  -5],
    [ -5,   0,   0,   0,   0,   0,   0,  -5],
    [  0,   0,   0,   5,   5,   0,   0,   0],
]

QUEEN_TABLE = [
    [-20, -10, -10,  -5,  -5, -10, -10, -20],
    [-10,   0,   0,   0,   0,   0,   0, -10],
    [-10,   0,   5,   5,   5,   5,   0, -10],
    [ -5,   0,   5,   5,   5,   5,   0,  -5],
    [  0,   0,   5,   5,   5,   5,   0,  -5],
    [-10,   5,   5,   5,   5,   5,   0, -10],
    [-10,   0,   5,   0,   0,   0,   0, -10],
    [-20, -10, -10,  -5,  -5, -10, -10, -20],
]

# King wants to hide in the corner during the middlegame
KING_MG_TABLE = [
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-20, -30, -30, -40, -40, -30, -30, -20],
    [-10, -20, -20, -20, -20, -20, -20, -10],
    [ 20,  20,   0,   0,   0,   0,  20,  20],
    [ 20,  30,  10,   0,   0,  10,  30,  20],
]

# In the endgame the king is an active piece: centralise it, keep it off
# the edges where it is easily mated.
KING_EG_TABLE = [
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10,   0,   0, -10, -20, -30],
    [-30, -10,  20,  30,  30,  20, -10, -30],
    [-30, -10,  30,  40,  40,  30, -10, -30],
    [-30, -10,  30,  40,  40,  30, -10, -30],
    [-30, -10,  20,  30,  30,  20, -10, -30],
    [-30, -30,   0,   0,   0,   0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50],
]

MG_TABLES = {
    'P': PAWN_TABLE,
    'N': KNIGHT_TABLE,
    'B': BISHOP_TABLE,
    'R': ROOK_TABLE,
    'Q': QUEEN_TABLE,
    'K': KING_MG_TABLE,
}
EG_TABLES = dict(MG_TABLES, K=KING_EG_TABLE)

# ── Pawn structure (mg, eg) ───────────────────────────────────────────────────
# Passed pawn: no enemy pawn in front of it on its own or an adjacent file,
# so nothing but pieces can stop it promoting. Worth more the further it
# has advanced (index = rank from its own side, 0..7) and much more in the
# endgame, when fewer pieces remain to blockade it.
PASSED_PAWN_MG = [0,  5, 10, 15, 25,  40,  60, 0]
PASSED_PAWN_EG = [0, 10, 15, 25, 45,  70, 110, 0]
# Doubled pawns block each other and cannot defend each other.
DOUBLED_PAWN_MG, DOUBLED_PAWN_EG = -10, -20     # per extra pawn on a file
# Isolated pawn: no friendly pawn on either adjacent file can ever defend it.
ISOLATED_PAWN_MG, ISOLATED_PAWN_EG = -10, -15

# ── Bishop pair (mg, eg) ──────────────────────────────────────────────────────
# Two bishops cover both square colours, which one bishop (or a knight) can
# never do; the pair grows stronger as pawns come off and the board opens.
BISHOP_PAIR_MG, BISHOP_PAIR_EG = 30, 50

# ── Rooks on open files (mg, eg) ──────────────────────────────────────────────
# A rook needs open lines. On a file with no pawns it can reach the enemy
# position; with only enemy pawns on it ("semi-open") it attacks them.
ROOK_OPEN_FILE_MG, ROOK_OPEN_FILE_EG = 25, 10
ROOK_SEMI_OPEN_FILE_MG, ROOK_SEMI_OPEN_FILE_EG = 12, 5

# ── Mobility (mg, eg per square, relative to a typical count) ─────────────────
# A piece with more squares to go to has more options and is harder to
# trap. Counted: squares a knight/bishop/rook/queen could move to that are
# not occupied by its own side (pins and checks ignored, for speed).
# Scored relative to a typical count, so an average piece scores about 0
# and material values keep their usual meaning.
#            per square (mg, eg)   typical count
MOBILITY = {'N': (4, 4,            4),
            'B': (5, 5,            7),
            'R': (2, 4,            7),
            'Q': (1, 2,           14)}

# ── King safety (middlegame only) ─────────────────────────────────────────────
# With queens and rooks on the board a king needs cover. Counted on the
# king's file and the two next to it:
#   shield: own pawns one rank in front (or two ranks, worth less)
#   open files: no own pawn on that file gives heavy pieces a way in
# Endgame weight is zero: with little material left the king should be
# active, which KING_EG_TABLE already rewards.
KING_SHIELD_NEAR_MG = 12        # own pawn directly in front (rank +1)
KING_SHIELD_FAR_MG  = 6         # own pawn two ranks in front (rank +2)
KING_OPEN_FILE_MG   = -15       # king-side file with no own pawn

# ── Feature switches ──────────────────────────────────────────────────────────
# For ablation tests (does the engine play better without a feature?).
# A disabled feature is skipped entirely, so its speed cost goes too.
#
# Both are OFF by default. In 60-game v2 matches (0.2 s/move) the engine with
# each feature scored 0.483 (king safety) and 0.458 (mobility) against the
# same engine without it. v3 re-screens at 0.3 s scored 0.425 and 0.450.
# The code is kept so they can be re-tested, e.g. after tuning their weights.
# See CHANGELOG.md.
USE_MOBILITY    = False
USE_KING_SAFETY = False
# Side to move is worth a little, because that side chooses the next threat.
# On by default: a 60-game match scored 0.608 against the same engine with
# the bonus off (paired 95% CI 0.515-0.701). The bonus is equal in
# middlegame and endgame so the blend does not change it.
USE_TEMPO = True
TEMPO = 10

# Game phase: how much each piece counts towards "still a middlegame".
PHASE_WEIGHTS = {'N': 1, 'B': 1, 'R': 2, 'Q': 4}
MAX_PHASE = 24          # start position: 4 knights + 4 bishops + 4*2 rooks + 2*4 queens


# ═════════════════════════════════════════════════════════════════════════════
# EVALUATION
# ═════════════════════════════════════════════════════════════════════════════

def _blend(mg: int, eg: int, phase: int) -> int:
    """Interpolate between middlegame and endgame scores.

    Rounds toward zero, not down: with floor division a position and its
    colour-mirrored twin could differ by one centipawn, breaking symmetry.
    """
    phase = min(phase, MAX_PHASE)
    total = mg * phase + eg * (MAX_PHASE - phase)
    return total // MAX_PHASE if total >= 0 else -((-total) // MAX_PHASE)


def _is_passed(row, col, white: bool, enemy_pawns) -> bool:
    """No enemy pawn ahead of (row, col) on its own or an adjacent file."""
    if white:   # White moves toward row 0
        return not any(er < row and abs(ec - col) <= 1 for er, ec in enemy_pawns)
    return not any(er > row and abs(ec - col) <= 1 for er, ec in enemy_pawns)


def _pawn_structure(white_pawns, black_pawns):
    """Passed, doubled and isolated pawns. Returns (mg, eg), White's view.

    white_pawns / black_pawns are lists of (row, col). Row 0 is rank 8, so
    White pawns advance toward row 0 and Black pawns toward row 7.
    """
    mg = eg = 0
    white_files = [0] * 8
    black_files = [0] * 8
    for _, c in white_pawns:
        white_files[c] += 1
    for _, c in black_pawns:
        black_files[c] += 1

    for files, sign in ((white_files, 1), (black_files, -1)):
        for c in range(8):
            if files[c] > 1:
                mg += sign * DOUBLED_PAWN_MG * (files[c] - 1)
                eg += sign * DOUBLED_PAWN_EG * (files[c] - 1)

    for pawns, own_files, enemies, sign in ((white_pawns, white_files, black_pawns, 1),
                                            (black_pawns, black_files, white_pawns, -1)):
        for r, c in pawns:
            left = own_files[c - 1] if c > 0 else 0
            right = own_files[c + 1] if c < 7 else 0
            if left == 0 and right == 0:
                mg += sign * ISOLATED_PAWN_MG
                eg += sign * ISOLATED_PAWN_EG
            if _is_passed(r, c, sign == 1, enemies):
                rank = 7 - r if sign == 1 else r     # 1 on its starting rank
                mg += sign * PASSED_PAWN_MG[rank]
                eg += sign * PASSED_PAWN_EG[rank]
    return mg, eg


# Pawn-structure cache. The pawn terms depend only on where the pawns are,
# and pawns move rarely compared with pieces, so the same pawn placement is
# evaluated over and over in a search. Caching by placement saves most of
# that work. Bounded: emptied when it reaches PAWN_CACHE_MAX entries.
PAWN_CACHE_MAX = 1 << 16
_pawn_cache = {}


def _pawn_structure_cached(white_pawns, black_pawns):
    key = (tuple(white_pawns), tuple(black_pawns))
    result = _pawn_cache.get(key)
    if result is None:
        if len(_pawn_cache) >= PAWN_CACHE_MAX:
            _pawn_cache.clear()
        result = _pawn_cache[key] = _pawn_structure(white_pawns, black_pawns)
    return result


def _mobility(squares, pieces):
    """Mobility score (mg, eg), White's view, for [(piece, row, col), ...]."""
    mg = eg = 0
    for piece, r, c in pieces:
        white = piece.isupper()
        ptype = piece.upper()
        count = 0
        if ptype == 'N':
            for tr, tc in KNIGHT_TARGETS[r][c]:
                target = squares[tr][tc]
                if target == '.' or target.isupper() != white:
                    count += 1
        else:
            rays = (DIAGONAL_RAYS[r][c] if ptype == 'B' else
                    STRAIGHT_RAYS[r][c] if ptype == 'R' else
                    DIAGONAL_RAYS[r][c] + STRAIGHT_RAYS[r][c])
            for ray in rays:
                for tr, tc in ray:
                    target = squares[tr][tc]
                    if target == '.':
                        count += 1
                        continue
                    if target.isupper() != white:
                        count += 1          # can capture
                    break
        per_mg, per_eg, typical = MOBILITY[ptype]
        sign = 1 if white else -1
        mg += sign * per_mg * (count - typical)
        eg += sign * per_eg * (count - typical)
    return mg, eg


def _king_safety(squares, king_sq: dict) -> int:
    """Middlegame king-safety score, White's view."""
    score = 0
    for color, pawn, step, sign in (('w', 'P', -1, 1), ('b', 'p', 1, -1)):
        kr, kc = king_sq[color]
        for c in range(max(kc - 1, 0), min(kc + 1, 7) + 1):
            near, far = kr + step, kr + 2 * step
            if 0 <= near < 8 and squares[near][c] == pawn:
                score += sign * KING_SHIELD_NEAR_MG
            elif 0 <= far < 8 and squares[far][c] == pawn:
                score += sign * KING_SHIELD_FAR_MG
            if not any(squares[r][c] == pawn for r in range(8)):
                score += sign * KING_OPEN_FILE_MG
    return score


def evaluate(board: Board) -> int:
    """
    Static evaluation of the position.
    Returns score in centipawns from White's perspective.
    """
    mg = eg = 0
    phase = 0
    white_pawns, black_pawns = [], []
    white_bishops = black_bishops = 0
    white_rooks, black_rooks = [], []
    mobile = []                          # (piece, row, col) of N, B, R, Q
    for row in range(8):
        for col in range(8):
            piece = board.squares[row][col]
            if piece == '.':
                continue

            ptype = piece.upper()
            value = PIECE_VALUES[ptype]
            phase += PHASE_WEIGHTS.get(ptype, 0)
            if ptype in MOBILITY:
                mobile.append((piece, row, col))
            if piece == 'P':
                white_pawns.append((row, col))
            elif piece == 'p':
                black_pawns.append((row, col))
            elif piece == 'R':
                white_rooks.append(col)
            elif piece == 'r':
                black_rooks.append(col)
            elif piece == 'B':
                white_bishops += 1
            elif piece == 'b':
                black_bishops += 1

            if piece.isupper():          # White piece
                mg += value + MG_TABLES[ptype][row][col]
                eg += value + EG_TABLES[ptype][row][col]
            else:                        # Black piece (mirror the table)
                mg -= value + MG_TABLES[ptype][7 - row][col]
                eg -= value + EG_TABLES[ptype][7 - row][col]

    pmg, peg = _pawn_structure_cached(white_pawns, black_pawns)
    mg += pmg
    eg += peg

    if white_rooks or black_rooks:
        white_files = {c for _, c in white_pawns}
        black_files = {c for _, c in black_pawns}
        for files, own, enemy, sign in ((white_rooks, white_files, black_files, 1),
                                        (black_rooks, black_files, white_files, -1)):
            for c in files:
                if c not in own:
                    if c not in enemy:
                        mg += sign * ROOK_OPEN_FILE_MG
                        eg += sign * ROOK_OPEN_FILE_EG
                    else:
                        mg += sign * ROOK_SEMI_OPEN_FILE_MG
                        eg += sign * ROOK_SEMI_OPEN_FILE_EG

    if USE_KING_SAFETY:
        mg += _king_safety(board.squares, board.king_sq)

    if USE_MOBILITY:
        mmg, meg = _mobility(board.squares, mobile)
        mg += mmg
        eg += meg

    if white_bishops >= 2:
        mg += BISHOP_PAIR_MG
        eg += BISHOP_PAIR_EG
    if black_bishops >= 2:
        mg -= BISHOP_PAIR_MG
        eg -= BISHOP_PAIR_EG

    score = _blend(mg, eg, phase)
    if USE_TEMPO:
        score += TEMPO if board.turn == 'w' else -TEMPO
    return score
