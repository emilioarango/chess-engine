#!/usr/bin/env python3
"""tools/engine_adapter.py: run an engine version behind a tiny line protocol.

Used by tools/match.py so different engine versions (whose modules share
names like `board` and `search`) each run in their own process. The protocol
is a subset of UCI:

    position fen <FEN> [moves <m1> <m2> ...]
    go movetime <milliseconds>
    ucinewgame
    quit

and answers `go` with optional `info ...` lines and then `bestmove <move>`.
Only protocol lines go to stdout; anything an engine prints goes to stderr.

Engine kinds
  v3  the current engine: search_position(board, movetime=...).
  v2  the frozen v2 engine (baseline/v2), same search entry point as v3.
  v1  the frozen original (baseline/v1), which only has a fixed-depth
      search and cannot be interrupted. This adapter drives it by
      iterative deepening from the outside: it searches depth 1, 2, 3, ...
      and starts the next depth only if, judging by how fast the last
      depths grew, it should finish within the time budget. v1 itself is
      never modified. If v1 returns no move (its known bug when every move
      loses to mate), the adapter plays its first legal move instead and
      reports `info string adapter-fallback`.
"""

import argparse
import ast
import contextlib
import importlib
import os
import sys
import time

PROTOCOL_OUT = sys.stdout


def send(line):
    PROTOCOL_OUT.write(line + "\n")
    PROTOCOL_OUT.flush()


def load_engine(kind, engine_dir):
    sys.path.insert(0, os.path.abspath(engine_dir))
    import board as board_mod
    import moves as moves_mod
    import search as search_mod
    return board_mod, moves_mod, search_mod


def build_board(board_mod, moves_mod, fen, ucis):
    board = board_mod.Board(fen)
    for uci in ucis:
        legal = {m.to_algebraic(): m for m in moves_mod.get_legal_moves(board)}
        if uci not in legal:
            raise ValueError("illegal move in position command: %s" % uci)
        board.make_move(legal[uci])
    return board


def go_v2(search_mod, board, movetime):
    result = search_mod.search_position(board, movetime=movetime)
    send("info depth %d nodes %d time %d" % (result.depth, result.nodes,
                                             int(result.time * 1000)))
    return result.move


def go_v1(search_mod, moves_mod, board, movetime):
    start = time.perf_counter()
    best, depth, times = None, 0, []
    while True:
        elapsed = time.perf_counter() - start
        if times:
            # Predict the next depth from the growth of the last ones
            # (at least 3x per ply, a typical alpha-beta branching factor).
            growth = max(3.0, times[-1] / times[-2]) if len(times) > 1 and times[-2] > 0 else 6.0
            if elapsed + times[-1] * growth > movetime:
                break
        if depth >= 30:
            break
        t0 = time.perf_counter()
        move = search_mod.find_best_move(board, depth + 1)
        times.append(time.perf_counter() - t0)
        depth += 1
        best = move
    send("info depth %d time %d" % (depth, int((time.perf_counter() - start) * 1000)))
    if best is None:
        legal = moves_mod.get_legal_moves(board)
        if legal:
            send("info string adapter-fallback")
            best = legal[0]
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["v1", "v2", "v3"], required=True)
    ap.add_argument("--dir", required=True, help="directory holding the engine modules")
    ap.add_argument("--set", action="append", default=[], metavar="MODULE.NAME=VALUE",
                    help="override a module constant after import, e.g. "
                         "evaluate.USE_MOBILITY=False (for ablation tests)")
    args = ap.parse_args()

    # Engines print their own summaries; keep them off the protocol stream.
    with contextlib.redirect_stdout(sys.stderr):
        board_mod, moves_mod, search_mod = load_engine(args.kind, args.dir)
        for override in args.set:
            target, value = override.split("=", 1)
            module_name, attr = target.rsplit(".", 1)
            module = importlib.import_module(module_name)
            if not hasattr(module, attr):
                raise SystemExit("no such setting: %s" % target)
            setattr(module, attr, ast.literal_eval(value))

    board = board_mod.Board()
    for raw in sys.stdin:
        parts = raw.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == "quit":
            break
        if cmd == "ucinewgame":
            if hasattr(search_mod, "new_game"):
                search_mod.new_game()
        elif cmd == "position":
            moves_at = parts.index("moves") if "moves" in parts else len(parts)
            fen = " ".join(parts[2:moves_at]) if parts[1] == "fen" else board_mod.Board.STARTING_FEN
            board = build_board(board_mod, moves_mod, fen, parts[moves_at + 1:])
        elif cmd == "go":
            movetime = int(parts[parts.index("movetime") + 1]) / 1000.0
            with contextlib.redirect_stdout(sys.stderr):
                if args.kind in ("v2", "v3"):
                    move = go_v2(search_mod, board, movetime)
                else:
                    move = go_v1(search_mod, moves_mod, board, movetime)
            send("bestmove %s" % (move.to_algebraic() if move else "0000"))
        elif cmd == "isready":
            send("readyok")


if __name__ == "__main__":
    main()
