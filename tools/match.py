#!/usr/bin/env python3
"""tools/match.py: play two engine versions against each other.

Each opening below is played twice, once with each engine as White, at the
same time per move. Games are refereed with the current rules module
(checkmate, stalemate, threefold repetition, fifty-move rule, dead
positions). A game still running after --max-plies is scored as a draw
and counted separately as "adjudicated".

    python -B tools/match.py --movetime 0.3                # v2 vs v1, all openings
    python -B tools/match.py --movetime 0.3 --openings 4 --json out.json

Reported: wins/draws/losses from the first engine's point of view, errors
(illegal or missing moves; the offending side loses), the score and an Elo
difference with a 95% confidence interval (Wilson score interval over game
results, treating a draw as half a point). Small matches have wide intervals; read them as such. Timed
results depend on the machine.
"""

import argparse
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from board import Board  # noqa: E402
from moves import get_legal_moves  # noqa: E402
from rules import game_result  # noqa: E402

ADAPTER = os.path.join(ROOT, "tools", "engine_adapter.py")
ENGINES = {
    "v2": ("v2", ROOT),
    "v1": ("v1", os.path.join(ROOT, "baseline", "v1")),
}


def resolve_engine(spec):
    """'v2' (working tree), 'v1' (frozen original) or 'rev:<commit>': any
    committed v2 version, extracted with git archive into a temporary
    directory so it can be played against the working tree.

    Any of these may be followed by '|module.NAME=value' overrides, e.g.
    'rev:abc123|evaluate.USE_MOBILITY=False', for ablation tests. Returns
    (kind, directory, overrides)."""
    base, *overrides = spec.split("|")
    kind, directory = _resolve_base(base)
    return kind, directory, overrides


def _resolve_base(spec):
    if spec.startswith("uci:"):
        # The real UCI front end (uci.py) of a version: "uci:v2" for the
        # working tree or "uci:rev:<commit>".
        _, directory = _resolve_base(spec[4:])
        return ("uci", directory)
    if spec in ENGINES:
        return ENGINES[spec]
    if spec.startswith("rev:"):
        rev = spec[4:]
        directory = tempfile.mkdtemp(prefix="engine-%s-" % rev.replace("/", "_"))
        archive = subprocess.run(["git", "archive", rev], cwd=ROOT, capture_output=True,
                                 check=True).stdout
        subprocess.run(["tar", "-x", "-C", directory], input=archive, check=True)
        return ("v2", directory)
    raise SystemExit("unknown engine %r (use v1, v2 or rev:<commit>)" % spec)

# Fixed, well-known opening lines (UCI moves from the start position). They
# only give the games different starting points; neither engine uses a book.
OPENINGS = [
    ("Italian",       "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5"),
    ("Sicilian",      "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6"),
    ("French",        "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6"),
    ("Caro-Kann",     "e2e4 c7c6 d2d4 d7d5 b1c3 d5e4 c3e4"),
    ("QGD",           "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6"),
    ("King's Indian", "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7 e2e4 d7d6"),
    ("English",       "c2c4 e7e5 b1c3 g8f6 g2g3 d7d5"),
    ("London",        "d2d4 d7d5 c1f4 g8f6 e2e3 c7c5"),
    ("Ruy Lopez",     "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6"),
    ("Scandinavian",  "e2e4 d7d5 e4d5 d8d5 b1c3 d5a5"),
    # Added in Phase 4 for longer matches; the first ten are unchanged, so
    # earlier results are reproduced with --openings 10.
    ("Petroff",       "e2e4 e7e5 g1f3 g8f6 f3e5 d7d6 e5f3 f6e4"),
    ("Scotch",        "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4"),
    ("Vienna",        "e2e4 e7e5 b1c3 g8f6 f2f4 d7d5"),
    ("Pirc",          "e2e4 d7d6 d2d4 g8f6 b1c3 g7g6"),
    ("Alekhine",      "e2e4 g8f6 e4e5 f6d5 d2d4 d7d6"),
    ("Sicilian Alapin", "e2e4 c7c5 c2c3 g8f6 e4e5 f6d5"),
    ("Najdorf",       "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6"),
    ("French Tarrasch", "e2e4 e7e6 d2d4 d7d5 b1d2 c7c5"),
    ("Caro Advance",  "e2e4 c7c6 d2d4 d7d5 e4e5 c8f5"),
    ("Slav",          "d2d4 d7d5 c2c4 c7c6 g1f3 g8f6"),
    ("QGA",           "d2d4 d7d5 c2c4 d5c4 g1f3 g8f6 e2e3 e7e6"),
    ("Nimzo-Indian",  "d2d4 g8f6 c2c4 e7e6 b1c3 f8b4"),
    ("Queen's Indian", "d2d4 g8f6 c2c4 e7e6 g1f3 b7b6"),
    ("Grunfeld",      "d2d4 g8f6 c2c4 g7g6 b1c3 d7d5"),
    ("Dutch",         "d2d4 f7f5 g2g3 g8f6 f1g2 e7e6"),
    ("Benoni",        "d2d4 g8f6 c2c4 c7c5 d4d5 e7e6"),
    ("Catalan",       "d2d4 g8f6 c2c4 e7e6 g2g3 d7d5 f1g2"),
    ("Reti",          "g1f3 d7d5 c2c4 e7e6 g2g3 g8f6"),
    ("English Sym",   "c2c4 c7c5 b1c3 b8c6 g2g3 g7g6"),
    ("Bird",          "f2f4 d7d5 g1f3 g8f6 e2e3 g7g6"),
]


class Engine:
    def __init__(self, name):
        kind, directory, overrides = resolve_engine(name)
        self.name = name
        if kind == "uci":
            if overrides:
                raise SystemExit("overrides are not supported for uci: engines")
            command = [sys.executable, "-B", os.path.join(directory, "uci.py")]
        else:
            command = [sys.executable, "-B", ADAPTER, "--kind", kind, "--dir", directory]
            for override in overrides:
                command += ["--set", override]
        self.proc = subprocess.Popen(
            command,
            cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.fallbacks = 0
        if kind == "uci":
            self.send("uci")
            self._wait_for("uciok")
            self.send("isready")
            self._wait_for("readyok")

    def _wait_for(self, token):
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise SystemExit("engine %s exited during handshake" % self.name)
            if line.split()[:1] == [token]:
                return

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def new_game(self):
        self.send("ucinewgame")

    def best_move(self, moves, movetime):
        self.send("position startpos moves " + " ".join(moves) if moves else "position startpos")
        self.send("go movetime %d" % int(movetime * 1000))
        while True:
            line = self.proc.stdout.readline()
            if not line:
                return None                         # engine died
            parts = line.split()
            if parts[:3] == ["info", "string", "adapter-fallback"]:
                self.fallbacks += 1
            if parts and parts[0] == "bestmove":
                return parts[1] if len(parts) > 1 else None

    def close(self):
        try:
            self.send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def play_game(white, black, opening_moves, movetime, max_plies):
    board = Board()
    moves = []
    for uci in opening_moves:
        board.make_move({m.to_algebraic(): m for m in get_legal_moves(board)}[uci])
        moves.append(uci)
    white.new_game()
    black.new_game()
    think = {white.name: [], black.name: []}

    while True:
        result = game_result(board)
        if result is not None:
            return result.score, result.reason, moves, think
        if len(moves) >= max_plies:
            return "1/2-1/2", "adjudicated (move limit)", moves, think
        engine = white if board.turn == "w" else black
        t0 = time.perf_counter()
        uci = engine.best_move(moves, movetime)
        think[engine.name].append(time.perf_counter() - t0)
        legal = {m.to_algebraic(): m for m in get_legal_moves(board)}
        if uci not in legal:
            loser_white = board.turn == "w"
            return ("0-1" if loser_white else "1-0",
                    "error: %s played %r" % (engine.name, uci), moves, think)
        board.make_move(legal[uci])
        moves.append(uci)


def elo_from_score(score):
    if score <= 0:
        return float("-inf")
    if score >= 1:
        return float("inf")
    return -400 * math.log10(1 / score - 1)


def score_interval(score, n, z=1.96):
    """95% Wilson score interval for a match score (draws count as half a
    point). Unlike the plain normal approximation it stays meaningful at
    0% and 100%, where the normal interval collapses to a single point."""
    if n == 0:
        return 0.0, 1.0
    centre = (score + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(score * (1 - score) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(centre - half, 0.0), min(centre + half, 1.0)


def summarise(results, first):
    w = sum(1 for r in results if r["points"][first] == 1)
    d = sum(1 for r in results if r["points"][first] == 0.5)
    l = sum(1 for r in results if r["points"][first] == 0)
    n = len(results)
    score = (w + d / 2) / n if n else 0.5
    lo, hi = score_interval(score, n)
    return {"games": n, "wins": w, "draws": d, "losses": l, "score": score,
            "score_95ci": [lo, hi],
            "elo": elo_from_score(score), "elo_95ci": [elo_from_score(lo), elo_from_score(hi)],
            "errors": sum(1 for r in results if r["reason"].startswith("error")),
            "adjudicated": sum(1 for r in results if r["reason"].startswith("adjudicated"))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engines", nargs=2, default=["v2", "v1"], metavar="ENGINE",
                    help="v2 (working tree), v1 (original) or rev:<commit>, optionally "
                         "followed by |module.NAME=value overrides")
    ap.add_argument("--movetime", type=float, default=0.3, help="seconds per move")
    ap.add_argument("--openings", type=int, default=len(OPENINGS),
                    help="use the first N openings (each played with both colours)")
    ap.add_argument("--max-plies", type=int, default=300)
    ap.add_argument("--json", metavar="PATH")
    args = ap.parse_args()

    first, second = args.engines
    engines = {first: Engine(first), second: Engine(second)}
    results = []
    started = time.time()
    try:
        for name, line in OPENINGS[:args.openings]:
            for white_name in (first, second):
                black_name = second if white_name == first else first
                score, reason, moves, think = play_game(
                    engines[white_name], engines[black_name], line.split(),
                    args.movetime, args.max_plies)
                wp = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[score]
                points = {white_name: wp, black_name: 1 - wp}
                results.append({
                    "opening": name, "white": white_name, "black": black_name,
                    "result": score, "reason": reason, "plies": len(moves),
                    "points": points, "moves": " ".join(moves),
                    "avg_think_s": {k: (sum(v) / len(v) if v else 0) for k, v in think.items()},
                })
                print("%-14s %s-%s  %-7s %-26s %3d plies  think %s %.2fs / %s %.2fs" % (
                    name, white_name, black_name, score, reason, len(moves),
                    first, results[-1]["avg_think_s"][first],
                    second, results[-1]["avg_think_s"][second]), flush=True)
    finally:
        for e in engines.values():
            e.close()

    summary = summarise(results, first)
    summary["adapter_fallbacks"] = {k: e.fallbacks for k, e in engines.items()}
    print("\n%s vs %s: +%d =%d -%d  (%d games, %d errors, %d adjudicated)" % (
        first, second, summary["wins"], summary["draws"], summary["losses"],
        summary["games"], summary["errors"], summary["adjudicated"]))
    print("score %.3f (95%% CI %.3f-%.3f)  Elo %+.0f  95%% CI [%+.0f, %+.0f]" % (
        summary["score"], summary["score_95ci"][0], summary["score_95ci"][1],
        summary["elo"], summary["elo_95ci"][0], summary["elo_95ci"][1]))
    print("adapter fallbacks:", summary["adapter_fallbacks"])
    print("wall time %.0f s" % (time.time() - started))

    if args.json:
        with open(args.json, "w") as f:
            json.dump({"settings": vars(args), "machine": {
                "python": platform.python_version(), "platform": platform.platform()},
                "summary": summary, "games": results}, f, indent=2, default=str)
            f.write("\n")


if __name__ == "__main__":
    main()
