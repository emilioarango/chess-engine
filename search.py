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
"""

from board import Board, Move
from moves import get_legal_moves, has_legal_move, is_in_check
from evaluate import evaluate, PIECE_VALUES
from rules import is_fifty_move_draw, is_insufficient_material
from typing import NamedTuple, Optional, Tuple
import time

MATE = 100_000          # score of "checkmate right now", before ply adjustment
MAX_PLY = 1_000         # no search goes this deep, so |score| > MATE - MAX_PLY means mate
INF = 1_000_000         # search window bound; larger than any reachable score
DRAW = 0                # no contempt: a draw is scored as exactly equal

# Index in board.keys of the position the current search started from.
# Repetitions at or after it happened inside the search tree.
_root_index = 0

# Number of positions visited (calls to _alpha_beta) by the most recent
# search. Used for benchmarking (nodes per second); it is only counted,
# never read by the search, so it cannot change which move is chosen.
nodes = 0


class SearchResult(NamedTuple):
    move: Optional[Move]    # None only when the side to move has no legal move
    score: int              # centipawns from White's perspective, or a mate score
    nodes: int              # positions visited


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
    return sorted(moves, key=lambda m: _mvv_lva(board, m), reverse=True)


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


def _alpha_beta(board: Board, depth: int, alpha: int, beta: int,
                maximising: bool, ply: int) -> Tuple[int, Optional[Move]]:
    """
    Recursive minimax with alpha-beta pruning.

    `ply` is the distance from the root, used to score mates by distance.
    Returns (score, best_move).
    score is always from White's perspective (positive = White winning).
    """
    global nodes
    nodes += 1

    # ── Terminal conditions ──────────────────────────────────────────────────
    # Legal moves are generated once per node and reused for both the
    # checkmate/stalemate test and the move loop. At a leaf (depth 0) we
    # never loop over moves, so we only ask whether *any* legal move exists,
    # which usually stops after the first move tried.
    if depth == 0:
        legal_moves = None
        has_moves = has_legal_move(board)
    else:
        legal_moves = get_legal_moves(board)
        has_moves = bool(legal_moves)

    if not has_moves:
        if is_in_check(board, board.turn):
            # Checkmate. Subtracting ply makes a nearer mate a bigger win
            # for the attacker and a bigger loss for the defender.
            return (-(MATE - ply) if maximising else MATE - ply), None
        return 0, None                                  # stalemate

    # Rule-based draws are only scored below the root: at the root we must
    # still return a move even if the game could be claimed drawn there.
    # They come after the checkmate test, so mate on the 100th half-move wins.
    if ply > 0 and (is_fifty_move_draw(board)
                    or is_insufficient_material(board)
                    or _is_search_repetition(board)):
        return DRAW, None

    if depth == 0:
        return evaluate(board), None

    # ── Recursive case ───────────────────────────────────────────────────────
    legal_moves = _order_moves(board, legal_moves)
    # Start with a real move rather than None: even if every move scores
    # badly, the caller always gets a legal move back.
    best_move: Optional[Move] = legal_moves[0]

    if maximising:
        best_score = -INF
        for move in legal_moves:
            board.make_move(move)
            score, _ = _alpha_beta(board, depth - 1, alpha, beta, False, ply + 1)
            board.undo_move()

            if score > best_score:
                best_score = score
                best_move  = move
            alpha = max(alpha, score)
            if beta <= alpha:
                break          # ← Beta cut-off: minimiser won't allow this branch

        return best_score, best_move

    else:
        best_score = INF
        for move in legal_moves:
            board.make_move(move)
            score, _ = _alpha_beta(board, depth - 1, alpha, beta, True, ply + 1)
            board.undo_move()

            if score < best_score:
                best_score = score
                best_move  = move
            beta = min(beta, score)
            if beta <= alpha:
                break          # ← Alpha cut-off: maximiser won't allow this branch

        return best_score, best_move


# ── Public API ────────────────────────────────────────────────────────────────

def search_position(board: Board, depth: int) -> SearchResult:
    """
    Search the position to `depth` plies without printing anything.

    Returns a move whenever the side to move has a legal move; the move is
    None only if the game is already over by checkmate or stalemate.
    The board is left exactly as it was given.
    """
    if not isinstance(depth, int) or depth < 1:
        raise ValueError("search depth must be a positive integer, got %r" % (depth,))
    global nodes, _root_index
    nodes = 0
    _root_index = len(board.keys) - 1
    score, move = _alpha_beta(board, depth, -INF, INF, board.turn == 'w', 0)
    return SearchResult(move, score, nodes)


def format_score(score: int) -> str:
    """Human-readable score: '+0.35' (pawns) or 'Mate in 2' / '-Mate in 2'."""
    if is_mate_score(score):
        sign = '' if score > 0 else '-'
        return f"{sign}Mate in {mate_in_moves(score)}"
    return f"{score/100:+.2f}"


def find_best_move(board: Board, depth: int = 3) -> Optional[Move]:
    """
    Find the best move for the side to move and print a one-line summary.

    Args:
        board: Current position.
        depth: Search depth in plies (half-moves). Higher = stronger but slower.

    Returns:
        The best Move found, or None only if there are no legal moves.
    """
    start   = time.time()
    result  = search_position(board, depth)
    elapsed = time.time() - start

    color = 'White' if board.turn == 'w' else 'Black'
    print(f"  ┌ Engine ({color}): {result.move.to_algebraic() if result.move else '—'}"
          f"  score={format_score(result.score)}  depth={depth}  time={elapsed:.2f}s")

    return result.move
