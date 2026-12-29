"""
search.py — Minimax search with Alpha-Beta pruning

─────────────────────────────────────────────────────────────────────────────
MINIMAX
─────────────────────────────────────────────────────────────────────────────
Assume both sides play perfectly:
  • White (maximiser) always picks the move with the HIGHEST score.
  • Black (minimiser) always picks the move with the LOWEST score.

At depth 0 we call evaluate() to score the leaf position.

─────────────────────────────────────────────────────────────────────────────
ALPHA-BETA PRUNING
─────────────────────────────────────────────────────────────────────────────
Keep two bounds:
  alpha = best score the maximiser is already guaranteed
  beta  = best score the minimiser is already guaranteed

If at any node beta ≤ alpha, the other player will never allow us to reach
this position, so we can skip ("prune") the remaining siblings.

In practice this lets us search roughly twice as deep for the same time cost.

─────────────────────────────────────────────────────────────────────────────
MOVE ORDERING
─────────────────────────────────────────────────────────────────────────────
Alpha-beta is most effective when the best move is searched first.
A cheap heuristic: try captures (especially winning captures) before quiet moves.

─────────────────────────────────────────────────────────────────────────────
MATE SCORES
─────────────────────────────────────────────────────────────────────────────
A checkmate found `ply` half-moves below the root scores MATE - ply for the
winner. Two reasons for using a large *finite* number instead of infinity:

  • Distance matters. inf - 3 == inf, so with infinite scores a mate in 1
    and a mate in 5 look identical and the engine may "play around" a mate
    forever. MATE - ply makes shorter wins score higher and, for the losing
    side, longer resistance score higher.
  • Every real score (even being mated) must beat the starting bound -INF.
    With infinities a forced loss scored exactly -inf, never beat the
    initial best score, and the search returned no move at all.

─────────────────────────────────────────────────────────────────────────────
ITERATIVE DEEPENING AND TIME CONTROL
─────────────────────────────────────────────────────────────────────────────
Instead of jumping straight to depth N we search depth 1, then 2, then 3...
This looks wasteful but costs little, because each iteration is several
times bigger than all earlier ones together, and it buys two things:

  • An answer at any moment. With a time limit we stop mid-iteration and
    play the best move of the last *completed* iteration. A half-finished
    iteration is ignored: its best move may only look best because its
    rivals were never searched.
  • Better ordering. The previous iteration's best move is searched first
    at the root, where it is most likely to stay best, so alpha-beta cuts
    the remaining moves faster.

A timeout is signalled by raising SearchTimeout from deep inside the
recursion. That skips the undo_move calls on the way up, so the caller
undoes moves until the board is back at the root position.
"""

from board import Board, Move
from moves import get_legal_captures, get_legal_moves, has_legal_move, is_in_check
from evaluate import evaluate, PIECE_VALUES
from rules import is_fifty_move_draw, is_insufficient_material
from see import see
from tt import EXACT, LOWER, UPPER, TranspositionTable, score_from_tt, score_to_tt
from typing import Callable, NamedTuple, Optional, Tuple
import time

MATE = 100_000          # score of "checkmate right now", before ply adjustment
MAX_PLY = 1_000         # no search goes this deep, so |score| > MATE - MAX_PLY means mate
INF = 1_000_000         # search window bound; larger than any reachable score
DRAW = 0                # no contempt: a draw is scored as exactly equal
DELTA_MARGIN = 200      # qsearch may skip a capture that cannot raise alpha
USE_SEE = False         # SEE capture ordering; 60-game match was inconclusive
USE_SEE_PRUNE = False   # skip non-checking captures with SEE < 0
USE_DELTA = False       # delta pruning; 20-game screen did not beat v2
USE_PVS = False         # principal variation search; 60-game match was inconclusive
USE_ASPIRATION = False  # aspiration windows; 60-game match was inconclusive
ASPIRATION_MARGIN = 50  # centipawns; doubled on each failed re-search
USE_LMR = False         # late move reductions; 200-game match was inconclusive
LMR_MIN_DEPTH = 3       # shallower nodes are searched at full depth
LMR_MOVE_INDEX = 3      # first moves stay at full depth; later quiet moves may drop 1 ply
LMR_MIN_PIECES = 5      # skip LMR in sparse endings, where a reduced ply can hide a mate
USE_NULL = False        # null-move pruning; 60-game match scored 0.475
NULL_REDUCTION = 2      # plies dropped from the pass search, on top of the usual one
NULL_MIN_DEPTH = 3      # shallower nodes search every move

# Index in board.keys of the position the current search started from.
# Repetitions at or after it happened inside the search tree.
_root_index = 0
_in_null = False        # a null search may not pass again immediately

MAX_DEPTH = 64          # iteration cap when only a time limit is given
CHECK_EVERY = 32        # poll the clock / stop flag every this many nodes

# Number of positions visited by the most recent search: `nodes` counts
# full-width (_alpha_beta) positions and `qnodes` the positions visited
# beyond the horizon by quiescence search. Used for benchmarking only.
nodes = 0
qnodes = 0
QSEARCH_MAX_PLY = 100   # safety net; quiescence sequences end far sooner


class SearchResult(NamedTuple):
    move: Optional[Move]    # None only when the side to move has no legal move
    score: int              # centipawns from White's perspective, or a mate score
    nodes: int              # positions visited, quiescence included
    depth: int = 0          # deepest completed iteration (0: fallback move only)
    time: float = 0.0       # seconds spent
    pv: Tuple[Move, ...] = ()  # principal variation of the completed search
    seldepth: int = 0       # deepest ply reached, quiescence included


class SearchTimeout(Exception):
    """Raised inside the search when the time limit or stop flag is hit."""


# One table shared by successive searches in a game, so what was learned on
# one move helps the next. new_game() empties it.
TT = TranspositionTable()


def new_game():
    """Forget everything learned in earlier searches (new game / new position)."""
    TT.clear()
    _reset_ordering_heuristics()


# Time control for the current search (set by search_position).
_deadline: Optional[float] = None       # time.perf_counter() value, or None
_stop = None                            # object with is_set(), e.g. threading.Event
_root_first = None                      # move key to search first at the root
_node_limit = None                      # stop after this many nodes, or None
seldepth = 0                            # deepest ply reached in the current search


def _move_key(move: Move):
    return (move.from_sq, move.to_sq, move.promotion)


def is_mate_score(score: int) -> bool:
    return abs(score) > MATE - MAX_PLY


def mate_in_moves(score: int) -> int:
    """Full moves until mate for a mate score (positive: White mates)."""
    plies = MATE - abs(score)
    return (plies + 1) // 2


# ── Move ordering ─────────────────────────────────────────────────────────────

def _mvv_lva(board: Board, move: Move) -> int:
    """
    MVV-LVA: Most Valuable Victim – Least Valuable Attacker.
    Captures are scored by (victim value - attacker value / 10) so we
    prefer capturing a queen with a pawn over capturing a pawn with a queen.
    Returns 0 for quiet moves (not a capture).
    """
    target = board.squares[move.to_sq[0]][move.to_sq[1]]
    if target == '.':
        return 10 if move.promotion else 0     # promotions before quiet moves
    attacker = board.squares[move.from_sq[0]][move.from_sq[1]].upper()
    victim   = target.upper()
    return PIECE_VALUES.get(victim, 0) - PIECE_VALUES.get(attacker, 0) // 10


def _order_moves(board: Board, moves: list) -> list:
    """Captures first, by MVV-LVA (used by quiescence and as a fallback)."""
    return sorted(moves, key=lambda m: _mvv_lva(board, m), reverse=True)


def _order_captures(board: Board, moves: list) -> list:
    """Quiescence order: SEE first, then MVV-LVA for ties."""
    if not USE_SEE:
        return _order_moves(board, moves)
    return sorted(moves, key=lambda m: (see(board, m), _mvv_lva(board, m)), reverse=True)


# ── Move ordering for the main search ─────────────────────────────────────────
# Alpha-beta prunes most when the best move comes first, so moves are
# sorted by how likely they are to be best (biggest score first):
#
#   1. The transposition-table move: what an earlier search of this very
#      position found best. Usually still best.
#   2. Captures, most valuable victim first (MVV-LVA).
#   3. Promotions.
#   4. Killer moves: quiet moves that caused a cut-off at the same ply in
#      a sibling line. Positions at the same depth often share a refutation
#      (e.g. a quiet move that wins material by force).
#   5. Other quiet moves by the history heuristic: how often each
#      (from, to) move caused a cut-off anywhere in the search, weighted by
#      depth^2 so cut-offs near the root, which save most work, count more.
#
# Python's sort is stable, so ties keep move-generation order.

TT_MOVE_BONUS   = 1_000_000
CAPTURE_BONUS   =   100_000
PROMOTION_BONUS =    90_000
KILLER_BONUS    =    80_000     # first killer; the second gets 1_000 less
HISTORY_MAX     =    50_000     # history scores stay below the killer band

_killers = [[None, None] for _ in range(MAX_PLY)]
_history = {'w': {}, 'b': {}}   # colour -> {(from_sq, to_sq): score}
_pv = [[] for _ in range(MAX_PLY)]   # triangular principal-variation table


def _reset_ordering_heuristics():
    for slot in _killers:
        slot[0] = slot[1] = None
    _history['w'].clear()
    _history['b'].clear()


def _is_quiet(board: Board, move: Move) -> bool:
    """Not a capture (including en passant) and not a promotion."""
    if move.promotion is not None:
        return False
    tr, tc = move.to_sq
    if board.squares[tr][tc] != '.':
        return False
    fr, fc = move.from_sq
    # A pawn moving diagonally onto an empty square is an en-passant capture.
    return not (board.squares[fr][fc] in 'Pp' and fc != tc)


def _order_search_moves(board: Board, moves: list, ply: int, tt_move) -> list:
    killers = _killers[ply]
    history = _history[board.turn]
    squares = board.squares

    def score(move):
        key = _move_key(move)
        if key == tt_move:
            return TT_MOVE_BONUS
        tr, tc = move.to_sq
        fr, fc = move.from_sq
        victim = squares[tr][tc]
        if victim != '.' or (squares[fr][fc] in 'Pp' and fc != tc):
            attacker = squares[fr][fc].upper()
            value = PIECE_VALUES.get(victim.upper(), PIECE_VALUES['P'])  # ep: a pawn
            return CAPTURE_BONUS + value - PIECE_VALUES[attacker] // 10
        if move.promotion is not None:
            return PROMOTION_BONUS + PIECE_VALUES[move.promotion]
        if key == killers[0]:
            return KILLER_BONUS
        if key == killers[1]:
            return KILLER_BONUS - 1_000
        return history.get((move.from_sq, move.to_sq), 0)

    return sorted(moves, key=score, reverse=True)


def _record_cutoff(board: Board, move: Move, ply: int, depth: int):
    """A quiet move refuted this node: remember it as a killer and in history."""
    key = _move_key(move)
    killers = _killers[ply]
    if killers[0] != key:
        killers[1] = killers[0]
        killers[0] = key
    history = _history[board.turn]
    hkey = (move.from_sq, move.to_sq)
    history[hkey] = history.get(hkey, 0) + depth * depth
    if history[hkey] > HISTORY_MAX:
        # Halve everything so old successes fade and scores stay in band.
        for k in history:
            history[k] //= 2


# ── Alpha-Beta search ─────────────────────────────────────────────────────────

def _is_search_repetition(board: Board) -> bool:
    """
    Should the search score this position as a repetition draw?

    Inside the search tree a single earlier occurrence is enough: if a side
    can steer back into a position once, it can do so again, so the line is
    a draw with best play and searching it further only wastes time.
    Occurrences from the game *before* the root are different: the opponent
    already chose to allow them once and may avoid a repeat, so for those we
    require a true threefold (two earlier occurrences).
    """
    keys = board.keys
    current = keys[-1]
    limit = min(board.halfmove_clock, len(keys) - 1)
    before_root = 0
    for back in range(2, limit + 1, 2):
        index = len(keys) - 1 - back
        if keys[index] == current:
            if index >= _root_index:
                return True              # repeated within the search tree
            before_root += 1
            if before_root >= 2:
                return True              # threefold with game history
    return False


def _check_time():
    if ((_deadline is not None and time.perf_counter() >= _deadline)
            or (_stop is not None and _stop.is_set())
            or (_node_limit is not None and nodes + qnodes >= _node_limit)):
        raise SearchTimeout


def _note_ply(ply: int):
    global seldepth
    if ply > seldepth:
        seldepth = ply


def _quiesce(board: Board, alpha: int, beta: int, maximising: bool, ply: int,
             count: bool = True) -> int:
    """
    Quiescence search: keep searching captures until the position is quiet.

    A fixed-depth search stops in the middle of exchanges. Stopping right
    after QxP, before the reply PxQ, scores the position a pawn up instead
    of a queen down: the "horizon effect". So at depth 0 we continue with
    captures and queen promotions only, which quickly runs out of moves.

    Stand pat: when not in check, the side to move is not forced to
    capture, so the static evaluation is a lower bound on its score (it can
    always make some quiet move instead). If that alone beats the window we
    stop at once.

    In check there is no such option: every legal evasion is searched and
    there is no stand pat, otherwise a mated or forked king would be scored
    by the static material count. No evasion at all means checkmate.

    Returns the score from White's perspective, like _alpha_beta.
    """
    global qnodes
    _note_ply(ply)
    if count:
        qnodes += 1
        if qnodes % CHECK_EVERY == 0:
            _check_time()

    if is_in_check(board, board.turn):
        moves = get_legal_moves(board)
        if not moves:
            return -(MATE - ply) if maximising else MATE - ply
        best = -INF if maximising else INF
    else:
        # Captures are irreversible, so no repetition can arise here, but a
        # capture can leave a dead position (e.g. K+B v K) or a stalemate.
        if ply > 0 and (is_fifty_move_draw(board) or is_insufficient_material(board)):
            return DRAW
        if not has_legal_move(board):
            return DRAW
        best = evaluate(board)                       # stand pat
        if ply >= QSEARCH_MAX_PLY:
            return best
        if maximising:
            if best >= beta:
                return best
            alpha = max(alpha, best)
        else:
            if best <= alpha:
                return best
            beta = min(beta, best)
        moves = get_legal_captures(board)
        moves = _order_captures(board, moves)
    if is_in_check(board, board.turn):
        moves = _order_moves(board, moves)

    in_check = is_in_check(board, board.turn)
    for move in moves:
        # Losing or futile captures may be skipped, but not checks,
        # promotions, or evasions: those can still mate or win material
        # after the reply.
        if (USE_DELTA or USE_SEE_PRUNE) and not in_check and move.promotion is None:
            board.make_move(move)
            gives_check = is_in_check(board, board.turn)
            victim = move.captured
            board.undo_move()
            if not gives_check:
                if USE_DELTA:
                    gain = (PIECE_VALUES.get(victim.upper(), PIECE_VALUES["P"])
                            if victim != "." else PIECE_VALUES["P"])
                    if maximising and best + gain + DELTA_MARGIN <= alpha:
                        continue
                    if (not maximising) and best - gain - DELTA_MARGIN >= beta:
                        continue
                if USE_SEE_PRUNE and see(board, move) < 0:
                    continue
        board.make_move(move)
        score = _quiesce(board, alpha, beta, not maximising, ply + 1)
        board.undo_move()
        if maximising:
            if score > best:
                best = score
            alpha = max(alpha, score)
        else:
            if score < best:
                best = score
            beta = min(beta, score)
        if beta <= alpha:
            break
    return best


def _no_moves_score(board: Board, maximising: bool, ply: int) -> int:
    """Score of a position where the side to move has no legal move."""
    if is_in_check(board, board.turn):
        # Checkmate. Subtracting ply makes a nearer mate a bigger win for
        # the attacker and a bigger loss for the defender.
        return -(MATE - ply) if maximising else MATE - ply
    return DRAW                                         # stalemate


def _alpha_beta(board: Board, depth: int, alpha: int, beta: int,
                maximising: bool, ply: int) -> Tuple[int, Optional[Move]]:
    """
    Recursive minimax with alpha-beta pruning.

    `ply` is the distance from the root, used to score mates by distance.
    Returns (score, best_move).
    score is always from White's perspective (positive = White winning).
    """
    global nodes, _in_null
    nodes += 1
    _note_ply(ply)
    # Polling the clock costs far less than a node, but every 32 nodes is
    # still plenty: at ~20k nodes/s that is about 1.5 ms between checks.
    if nodes % CHECK_EVERY == 0:
        _check_time()

    # ── Horizon ──────────────────────────────────────────────────────────────
    # At depth 0 we never loop over moves, so we only ask whether *any*
    # legal move exists (to spot mate and stalemate), which usually stops
    # after the first move tried. Then quiescence search resolves pending
    # captures instead of trusting the static evaluation here.
    if depth == 0:
        if not has_legal_move(board):
            return _no_moves_score(board, maximising, ply), None
        if ply > 0 and (is_fifty_move_draw(board)
                        or is_insufficient_material(board)
                        or _is_search_repetition(board)):
            return DRAW, None
        _pv[ply] = []
        return _quiesce(board, alpha, beta, maximising, ply, count=False), None

    # ── Draws that depend on the path ───────────────────────────────────────
    # Checked before the transposition table: whether this position is a
    # repetition depends on how we got here, which the table cannot know.
    # Never at the root, which must return a move. (A dead or repeated
    # position cannot be checkmate, and stalemate scores 0 anyway, so
    # checking these before the mate test gives the same result.)
    if ply > 0 and (is_insufficient_material(board) or _is_search_repetition(board)):
        _pv[ply] = []
        return DRAW, None

    # ── Transposition table probe ────────────────────────────────────────────
    # Not within reach of the fifty-move rule: if the clock could hit 100
    # inside this subtree, a result stored when the clock was lower may be
    # wrong now, so we neither use nor store one. Never cut at the root: it
    # must always produce a move, and its repetition history may differ
    # from when an entry was stored.
    alpha_orig, beta_orig = alpha, beta
    key = board.hash
    use_tt = board.halfmove_clock + depth < 100
    entry = TT.probe(key)
    # The stored move is only used for ordering, which is always safe.
    tt_move = entry.move if entry is not None else None
    if use_tt and ply > 0:
        if entry is not None and entry.depth >= depth:
            score = score_from_tt(entry.score, ply, MATE - MAX_PLY)
            if entry.flag == EXACT:
                _pv[ply] = []
                return score, None
            if entry.flag == LOWER:
                alpha = max(alpha, score)
            else:
                beta = min(beta, score)
            if alpha >= beta:
                _pv[ply] = []
                return score, None

    # ── Terminal conditions ──────────────────────────────────────────────────
    legal_moves = get_legal_moves(board)
    if not legal_moves:
        _pv[ply] = []
        return _no_moves_score(board, maximising, ply), None
    # After the mate test, so mate on the 100th half-move still wins.
    if ply > 0 and is_fifty_move_draw(board):
        _pv[ply] = []
        return DRAW, None

    # Null move: if passing still beats the window, a real move will too.
    # Never at the root, in check, after another pass, or with only pawns.
    in_check = is_in_check(board, board.turn)
    # A wide window cannot produce a null cutoff, so the pass is tried only
    # when beta is already a real bound. The pass itself uses a null window.
    can_cut = (maximising and beta < INF) or ((not maximising) and alpha > -INF)
    if (USE_NULL and ply > 0 and depth >= NULL_MIN_DEPTH and not in_check
            and not _in_null and can_cut
            and _has_non_pawn_material(board, board.turn)):
        board.make_null()
        _in_null = True
        reduction = NULL_REDUCTION if depth >= 5 else 1
        try:
            if maximising:
                null_score, _ = _alpha_beta(board, depth - 1 - reduction,
                                            beta - 1, beta, False, ply + 1)
            else:
                null_score, _ = _alpha_beta(board, depth - 1 - reduction,
                                            alpha, alpha + 1, True, ply + 1)
        finally:
            _in_null = False
            board.undo_move()
        if maximising and null_score >= beta:
            _pv[ply] = []
            if use_tt:
                TT.store(key, depth, LOWER, score_to_tt(beta, ply, MATE - MAX_PLY), None)
            return beta, None
        if (not maximising) and null_score <= alpha:
            _pv[ply] = []
            if use_tt:
                TT.store(key, depth, UPPER, score_to_tt(alpha, ply, MATE - MAX_PLY), None)
            return alpha, None

    # ── Recursive case ───────────────────────────────────────────────────────
    legal_moves = _order_search_moves(board, legal_moves, ply, tt_move)
    if ply == 0 and _root_first is not None:
        # Previous iteration's best move goes first (iterative deepening).
        for i, move in enumerate(legal_moves):
            if _move_key(move) == _root_first:
                legal_moves.insert(0, legal_moves.pop(i))
                break
    # Start with a real move rather than None: even if every move scores
    # badly, the caller always gets a legal move back.
    best_move: Optional[Move] = legal_moves[0]

    _pv[ply] = []
    if maximising:
        best_score = -INF
        for index, move in enumerate(legal_moves):
            _pv[ply + 1] = []
            quiet = _is_quiet(board, move)
            board.make_move(move)
            reduction = _lmr_reduction(board, depth, ply, index, quiet, in_check)
            score = _search_child(board, depth, alpha, beta, False, ply + 1,
                                  index, reduction)
            board.undo_move()

            if score > best_score:
                best_score = score
                best_move  = move
                _pv[ply] = [move] + _pv[ply + 1]
            alpha = max(alpha, score)
            if beta <= alpha:
                if quiet:
                    _record_cutoff(board, move, ply, depth)
                break          # ← Beta cut-off: minimiser won't allow this branch
    else:
        best_score = INF
        for index, move in enumerate(legal_moves):
            _pv[ply + 1] = []
            quiet = _is_quiet(board, move)
            board.make_move(move)
            reduction = _lmr_reduction(board, depth, ply, index, quiet, in_check)
            score = _search_child(board, depth, alpha, beta, True, ply + 1,
                                  index, reduction)
            board.undo_move()

            if score < best_score:
                best_score = score
                best_move  = move
                _pv[ply] = [move] + _pv[ply + 1]
            beta = min(beta, score)
            if beta <= alpha:
                if quiet:
                    _record_cutoff(board, move, ply, depth)
                break          # ← Alpha cut-off: maximiser won't allow this branch

    # ── Transposition table store ────────────────────────────────────────────
    # Compare with the window we were *given*: a score at or below it is only
    # an upper bound (we stopped looking once nothing could get above
    # alpha), at or above it only a lower bound (we stopped at the cut-off).
    if use_tt:
        if best_score <= alpha_orig:
            flag = UPPER
        elif best_score >= beta_orig:
            flag = LOWER
        else:
            flag = EXACT
        TT.store(key, depth, flag, score_to_tt(best_score, ply, MATE - MAX_PLY),
                 _move_key(best_move))

    return best_score, best_move


def _has_non_pawn_material(board: Board, color: str) -> bool:
    """True if `color` has a piece other than king and pawns.

    Null-move pruning is refused without one: in a pawn ending, passing can
    look better than any real move.
    """
    for row in board.squares:
        for piece in row:
            if piece == '.' or piece.upper() in 'KP':
                continue
            if piece.isupper() == (color == 'w'):
                return True
    return False


def _lmr_reduction(board: Board, depth: int, ply: int, index: int,
                   quiet: bool, in_check: bool) -> int:
    """Plies to drop for a late quiet move. The board is already after the move.

    The first moves, captures, promotions, checks, and evasions stay at full
    depth. The root is never reduced: its best move is the one the engine
    will play. A reduced search that beats alpha is searched again at full
    depth by `_search_child`.
    """
    if (not USE_LMR or ply == 0 or depth < LMR_MIN_DEPTH
            or index < LMR_MOVE_INDEX or not quiet or in_check):
        return 0
    if is_in_check(board, board.turn):
        return 0
    # A one-ply reduction made the fixed-depth mate suite miss rook mates.
    # Sparse endings keep the full depth; middlegames still reduce.
    pieces = 0
    for row in board.squares:
        for piece in row:
            if piece != '.' and piece.upper() != 'K':
                pieces += 1
                if pieces >= LMR_MIN_PIECES:
                    return 1
    return 0


def _search_child(board: Board, depth: int, alpha: int, beta: int,
                  maximising: bool, ply: int, index: int, reduction: int) -> int:
    """Search one child, optionally at reduced depth.

    `maximising` is the child's side. A reduced search uses the same window
    rules as a full-depth search. If that reduced result beats the current
    bound, the child is searched again at full depth so a late move is not
    discarded on a shallow look.
    """
    child_depth = depth - 1 - reduction
    if not USE_PVS or index == 0:
        score, _ = _alpha_beta(board, child_depth, alpha, beta, maximising, ply)
    elif maximising:
        score, _ = _alpha_beta(board, child_depth, beta - 1, beta, True, ply)
        if alpha < score < beta:
            _pv[ply] = []
            score, _ = _alpha_beta(board, child_depth, alpha, beta, True, ply)
    else:
        score, _ = _alpha_beta(board, child_depth, alpha, alpha + 1, False, ply)
        if alpha < score < beta:
            _pv[ply] = []
            score, _ = _alpha_beta(board, child_depth, alpha, beta, False, ply)

    # Parent maximising means the child is minimising, and the reverse.
    parent_maximising = not maximising
    if reduction and ((parent_maximising and score > alpha)
                      or ((not parent_maximising) and score < beta)):
        _pv[ply] = []
        score, _ = _alpha_beta(board, depth - 1, alpha, beta, maximising, ply)
    return score


def _search_root(board: Board, depth: int, previous_score: Optional[int]):
    """Search the root, optionally inside an aspiration window.

    A fail-low or fail-high result is not trusted: the window is widened
    and the same depth is searched again. Mate scores and the first two
    iterations use a full window, because their scores jump too far for a
    narrow guess to be useful.
    """
    maximising = board.turn == 'w'
    if (not USE_ASPIRATION or depth < 3 or previous_score is None
            or is_mate_score(previous_score)):
        return _alpha_beta(board, depth, -INF, INF, maximising, 0)

    delta = ASPIRATION_MARGIN
    alpha = max(-INF, previous_score - delta)
    beta = min(INF, previous_score + delta)
    while True:
        score, move = _alpha_beta(board, depth, alpha, beta, maximising, 0)
        if score <= alpha:
            delta *= 2
            alpha = max(-INF, previous_score - delta)
            beta = min(INF, previous_score + delta)
        elif score >= beta:
            delta *= 2
            alpha = max(-INF, previous_score - delta)
            beta = min(INF, previous_score + delta)
        else:
            return score, move
        if alpha <= -INF and beta >= INF:
            return _alpha_beta(board, depth, -INF, INF, maximising, 0)


# ── Public API ────────────────────────────────────────────────────────────────

def search_position(board: Board, depth: Optional[int] = None,
                    movetime: Optional[float] = None, stop=None,
                    on_iteration: Optional[Callable[[SearchResult], None]] = None,
                    nodes_limit: Optional[int] = None
                    ) -> SearchResult:
    """
    Search the position by iterative deepening, without printing anything.

    Args:
        depth:    maximum depth in plies. Required unless movetime is given.
        movetime: time limit in seconds. The search stops when it runs out
                  and returns the best move of the last completed depth.
        stop:     optional object with is_set() (e.g. threading.Event);
                  when set, the search stops as if time had run out.
        on_iteration: called with a SearchResult after each completed depth.

    Returns a move whenever the side to move has a legal move; the move is
    None only if the game is already over by checkmate or stalemate.
    The board is left exactly as it was given, even after a timeout.
    """
    if depth is None and movetime is None and nodes_limit is None:
        raise ValueError("give a search depth, a movetime, a node limit, or a combination")
    if depth is not None and (not isinstance(depth, int) or depth < 1):
        raise ValueError("search depth must be a positive integer, got %r" % (depth,))
    if movetime is not None and not movetime > 0:
        raise ValueError("movetime must be a positive number of seconds, got %r" % (movetime,))
    if nodes_limit is not None and (not isinstance(nodes_limit, int) or nodes_limit < 1):
        raise ValueError("node limit must be a positive integer, got %r" % (nodes_limit,))
    max_depth = depth if depth is not None else MAX_DEPTH

    global nodes, qnodes, seldepth, _root_index, _deadline, _stop, _root_first, _node_limit
    start = time.perf_counter()
    nodes = 0
    qnodes = 0
    seldepth = 0
    _root_index = len(board.keys) - 1
    _deadline = start + movetime if movetime is not None else None
    _stop = stop
    _node_limit = nodes_limit
    _root_first = None
    root_history = len(board.history)
    TT.new_search()
    _reset_ordering_heuristics()

    legal = get_legal_moves(board)
    if not legal:
        score = 0
        if is_in_check(board, board.turn):
            score = -MATE if board.turn == 'w' else MATE
        return SearchResult(None, score, 0, 0, time.perf_counter() - start)

    # Fallback in case not even depth 1 finishes: the first move in capture
    # order. A legal move is always returned.
    best = SearchResult(_order_moves(board, legal)[0], 0, 0, 0, 0.0)

    try:
        previous_score = None
        for d in range(1, max_depth + 1):
            score, move = _search_root(board, d, previous_score)
            best = SearchResult(move, score, nodes + qnodes, d,
                                time.perf_counter() - start, tuple(_pv[0]), seldepth)
            _root_first = _move_key(move)
            previous_score = score
            if on_iteration is not None:
                on_iteration(best)
    except SearchTimeout:
        # The exception skipped undo_move calls on the way up; unwind them.
        while len(board.history) > root_history:
            board.undo_move()
    finally:
        _deadline = None
        _stop = None
        _node_limit = None

    return best._replace(nodes=nodes + qnodes, time=time.perf_counter() - start,
                         seldepth=seldepth)


def format_score(score: int) -> str:
    """Human-readable score: '+0.35' (pawns) or 'Mate in 2' / '-Mate in 2'."""
    if is_mate_score(score):
        sign = '' if score > 0 else '-'
        return f"{sign}Mate in {mate_in_moves(score)}"
    return f"{score/100:+.2f}"


def find_best_move(board: Board, depth: Optional[int] = 3,
                   movetime: Optional[float] = None) -> Optional[Move]:
    """
    Find the best move for the side to move and print a one-line summary.

    Args:
        board:    Current position.
        depth:    Maximum search depth in plies (None: limited by time only).
        movetime: Optional time limit in seconds.

    Returns:
        The best Move found, or None only if there are no legal moves.
    """
    result = search_position(board, depth=depth, movetime=movetime)

    color = 'White' if board.turn == 'w' else 'Black'
    print(f"  ┌ Engine ({color}): {result.move.to_algebraic() if result.move else '—'}"
          f"  score={format_score(result.score)}  depth={result.depth}"
          f"  nodes={result.nodes}  time={result.time:.2f}s")

    return result.move
