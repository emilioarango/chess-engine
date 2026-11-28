"""
main.py — Play chess against your engine in the terminal!

Usage:
    python main.py              # You play as White vs engine
    python main.py --black      # You play as Black vs engine
    python main.py --auto       # Engine vs Engine (watch it play itself)
    python main.py --depth 4    # Set search depth, 1-10 (default 3)
    python main.py --movetime 2 # Think for up to 2 seconds per move
    python main.py --fen "..."  # Start from a FEN position

Controls during the game:
    e2e4          Move from e2 to e4
    e7e8q         Promote pawn to queen
    undo          Take back your last move (+ engine's reply)
    resign        Resign the game
    fen           Print the current FEN string
    quit / exit   Quit
"""

import argparse
import sys
from board import Board, FenError, Move
from moves import get_legal_moves, is_in_check
from rules import game_result
from search import find_best_move


MIN_DEPTH, MAX_DEPTH = 1, 10


def _depth(text):
    """argparse type for --depth: an integer from MIN_DEPTH to MAX_DEPTH."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, got {text!r}")
    if not MIN_DEPTH <= value <= MAX_DEPTH:
        # Each extra ply multiplies the work several times over; in pure
        # Python anything past ~6 takes minutes per move, past 10 is hopeless.
        raise argparse.ArgumentTypeError(
            f"must be between {MIN_DEPTH} and {MAX_DEPTH}, got {value}")
    return value


MAX_MOVETIME = 3600.0


def _movetime(text):
    """argparse type for --movetime: seconds per move, > 0."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a number of seconds, got {text!r}")
    if not 0 < value <= MAX_MOVETIME:     # also rejects nan and inf
        raise argparse.ArgumentTypeError(
            f"must be more than 0 and at most {MAX_MOVETIME:g} seconds, got {text}")
    return value


def _fen(text):
    """argparse type for --fen: a validated Board."""
    try:
        return Board(text)
    except FenError as e:
        raise argparse.ArgumentTypeError(f"invalid FEN: {e}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Play chess against the engine in the terminal.")
    parser.add_argument('--black', action='store_true',
                        help="play as Black (default: White)")
    parser.add_argument('--auto', action='store_true',
                        help="engine vs engine; watch it play itself")
    parser.add_argument('--depth', type=_depth, metavar='N',
                        help=f"search depth in plies, {MIN_DEPTH}-{MAX_DEPTH} (default 3; "
                             "with --movetime it is a maximum)")
    parser.add_argument('--movetime', type=_movetime, metavar='SECONDS',
                        help="time limit per engine move, e.g. 2 or 0.5")
    parser.add_argument('--fen', type=_fen, metavar='FEN',
                        help="start from this position instead of the initial one")
    args = parser.parse_args(argv)
    if args.black and args.auto:
        parser.error("--black and --auto cannot be combined (in --auto the engine plays both sides)")
    board = args.fen if args.fen is not None else Board()
    depth = args.depth
    if depth is None and args.movetime is None:
        depth = 3
    return ('b' if args.black else 'w'), args.auto, (depth, args.movetime), board


def describe_limits(limits):
    depth, movetime = limits
    parts = []
    if depth is not None:
        parts.append(f"depth {depth}")
    if movetime is not None:
        parts.append(f"{movetime:g} s/move")
    return ", ".join(parts)


def print_header(human_color, auto, limits):
    depth = describe_limits(limits)
    print()
    print("  ♟  Chess Engine — Python from Scratch")
    print("  " + "─" * 38)
    if auto:
        print(f"  Mode:  Engine vs Engine  ({depth})")
    else:
        side = 'White' if human_color == 'w' else 'Black'
        print(f"  Mode:  You ({side}) vs Engine  ({depth})")
        print("  Moves: e2e4  ·  g1f3  ·  e7e8q")
        print("  Commands: undo · resign · fen · quit")
    print("  " + "─" * 38)


DRAW_MESSAGES = {
    'stalemate':             "Stalemate — it's a draw!",
    'fifty-move rule':       "Draw by the fifty-move rule.",
    'threefold repetition':  "Draw by threefold repetition.",
    'insufficient material': "Draw: neither side has enough material to mate.",
}


def game_over_message(board):
    """Check and print game-over conditions. Returns True if the game is over.

    Uses rules.game_result, the same rules the search uses. Fifty-move and
    threefold draws end the game automatically (there is nobody to claim them).
    """
    result = game_result(board)
    if result is None:
        return False
    if result.reason == 'checkmate':
        winner = 'White' if result.score == '1-0' else 'Black'
        print(f"\n  ♛  Checkmate!  {winner} wins!  ({result.score})\n")
    else:
        print(f"\n  ½  {DRAW_MESSAGES[result.reason]}  ({result.score})\n")
    return True


def human_turn(board) -> bool:
    """Prompt human for a move. Returns False if they want to quit."""
    legal = get_legal_moves(board)
    legal_alg = {m.to_algebraic() for m in legal}

    while True:
        try:
            raw = input("  Your move › ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n  Goodbye!")
            return False

        if raw in ('quit', 'exit'):
            print("  Goodbye!")
            return False

        if raw == 'resign':
            winner = 'Black' if board.turn == 'w' else 'White'
            print(f"\n  You resigned. {winner} wins!\n")
            return False

        if raw == 'fen':
            print(f"  FEN: {board.to_fen()}")
            continue

        if raw == 'undo':
            if len(board.history) >= 2:
                board.undo_move()   # Undo engine reply
                board.undo_move()   # Undo human move
                board.display()
            else:
                print("  Nothing to undo.")
            continue

        if len(raw) < 4:
            print("  ✗  Use coordinate notation, e.g. e2e4")
            continue

        try:
            move = Move.from_algebraic(raw)
        except (ValueError, IndexError):
            print("  ✗  Couldn't parse that move.")
            continue

        if move.to_algebraic() not in legal_alg:
            # Try to give a helpful hint
            piece_moves = [m.to_algebraic() for m in legal
                           if m.from_sq == move.from_sq]
            if piece_moves:
                print(f"  ✗  Illegal. That piece can go to: {', '.join(sorted(piece_moves))}")
            else:
                print("  ✗  Illegal move.")
            continue

        board.make_move(move)
        board.display()
        return True


def play():
    human_color, auto, limits, board = parse_args()
    depth, movetime = limits

    print_header(human_color, auto, limits)
    board.display(perspective=human_color if not auto else 'w')

    while True:
        if game_over_message(board):
            break

        if is_in_check(board, board.turn):
            print("  ⚠  Check!")

        if auto or board.turn != human_color:
            # Engine move
            print()
            move = find_best_move(board, depth=depth, movetime=movetime)
            if move is None:
                # Cannot happen: game_over_message ended the game if no legal
                # move existed. Fail loudly rather than stop silently (v1 did).
                print("  ✗  Internal error: engine found no move in a live position.",
                      file=sys.stderr)
                print(f"     FEN: {board.to_fen()}", file=sys.stderr)
                sys.exit(1)
            board.make_move(move)
            board.display(perspective=human_color if not auto else 'w')
        else:
            # Human move
            if not human_turn(board):
                break


if __name__ == '__main__':
    play()
