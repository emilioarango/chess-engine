#!/usr/bin/env python3
"""tools/match.py: play two engine versions against each other.

Each opening below is played twice, once with each engine as White, at the
same time per move. Games are refereed with the current rules module
(checkmate, stalemate, threefold repetition, fifty-move rule, dead
positions). A game still running after --max-plies is scored as a draw
and counted separately as "adjudicated".

    python -B tools/match.py --movetime 0.3                # v3 vs v2, all openings
    python -B tools/match.py --movetime 0.3 --openings 4 --json out.json
    python -B tools/match.py --engines v3 v2 --movetime 0.3 --games 20 --seed 1 --workers 4

Reported: wins/draws/losses from the first engine's point of view, errors
(illegal or missing moves; the offending side loses), the score and an Elo
difference with a 95% confidence interval (Wilson score interval over game
results, treating a draw as half a point). Small matches have wide intervals; read them as such. Timed
results depend on the machine.
"""

import argparse
import json
import math
import multiprocessing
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
    "v3": ("v3", ROOT),
    "v2": ("v2", os.path.join(ROOT, "baseline", "v2")),
    "v1": ("v1", os.path.join(ROOT, "baseline", "v1")),
}


_RESOLVED = {}


def resolve_engine(spec):
    """'v3' (working tree), 'v2' (frozen v2), 'v1' (frozen original),
    'rev:<commit>', 'uci:<engine>' or 'ext:<path-to-uci-binary>'.

    Any of these may be followed by '|module.NAME=value' overrides, e.g.
    'rev:abc123|evaluate.USE_MOBILITY=False', for ablation tests. Returns
    (kind, directory, overrides)."""
    if spec in _RESOLVED:
        return _RESOLVED[spec]
    base, *overrides = spec.split("|")
    kind, directory = _resolve_base(base)
    _RESOLVED[spec] = (kind, directory, overrides)
    return _RESOLVED[spec]


def _resolve_base(spec):
    if spec.startswith("uci:"):
        # The real UCI front end (uci.py) of a version: "uci:v3" for the
        # working tree, "uci:v2" for frozen v2, or "uci:rev:<commit>".
        _, directory = _resolve_base(spec[4:])
        return ("uci", directory)
    if spec.startswith("ext:"):
        path = spec[4:]
        if not os.path.isfile(path) and not os.path.isfile(os.path.abspath(path)):
            raise SystemExit("external engine not found: %s" % path)
        return ("ext", os.path.abspath(path))
    if spec in ENGINES:
        return ENGINES[spec]
    if spec.startswith("rev:"):
        rev = spec[4:]
        directory = tempfile.mkdtemp(prefix="engine-%s-" % rev.replace("/", "_"))
        archive = subprocess.run(["git", "archive", rev], cwd=ROOT, capture_output=True,
                                 check=True).stdout
        subprocess.run(["tar", "-x", "-C", directory], input=archive, check=True)
        return ("v3", directory)
    raise SystemExit("unknown engine %r (use v3, v2, v1, rev:<commit>, uci:<engine> or ext:<path>)" % spec)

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
        cwd = directory
        if kind == "uci":
            if overrides:
                raise SystemExit("overrides are not supported for uci: engines")
            command = [sys.executable, "-B", os.path.join(directory, "uci.py")]
        elif kind == "ext":
            if overrides:
                raise SystemExit("overrides are not supported for ext: engines")
            command = [directory]
            cwd = ROOT
        else:
            command = [sys.executable, "-B", ADAPTER, "--kind", kind, "--dir", directory]
            for override in overrides:
                command += ["--set", override]
        self.proc = subprocess.Popen(
            command,
            cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.fallbacks = 0
        if kind in ("uci", "ext"):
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


def play_pair(job):
    """Play one opening twice, with each engine as White.

    Each call starts its own engine processes, so independent pairs can run
    in separate workers. The opening line is fixed by the match seed before
    any worker starts.
    """
    pair_index, name, line, first, second, movetime, max_plies = job
    engines = {first: Engine(first), second: Engine(second)}
    pair_id = "%s#%d" % (name, pair_index)
    results = []
    try:
        for white_name in (first, second):
            black_name = second if white_name == first else first
            score, reason, moves, think = play_game(
                engines[white_name], engines[black_name], line.split(),
                movetime, max_plies)
            wp = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[score]
            points = {white_name: wp, black_name: 1 - wp}
            results.append({
                "opening": name, "pair_id": pair_id,
                "white": white_name, "black": black_name,
                "result": score, "reason": reason, "plies": len(moves),
                "points": points, "moves": " ".join(moves),
                "avg_think_s": {k: (sum(v) / len(v) if v else 0.0) for k, v in think.items()},
            })
    finally:
        for engine in engines.values():
            engine.close()
    fallbacks = {key: engine.fallbacks for key, engine in engines.items()}
    return pair_index, results, fallbacks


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


def pair_point_sums(results, first):
    """Points scored by `first` in each colour-reversed opening pair."""
    pairs = {}
    for result in results:
        key = result.get("pair_id") or result.get("opening")
        if key is None:
            continue
        pairs.setdefault(key, []).append(result["points"][first])
    return [sum(points) for points in pairs.values() if len(points) == 2]


def pentanomial_counts(pair_sums):
    """Counts of pair totals 0, 0.5, 1, 1.5, 2 (LL, LD/DL, DD/WL, WD/DW, WW)."""
    buckets = {0.0: 0, 0.5: 0, 1.0: 0, 1.5: 0, 2.0: 0}
    for total in pair_sums:
        buckets[total] = buckets.get(total, 0) + 1
    return [buckets[0.0], buckets[0.5], buckets[1.0], buckets[1.5], buckets[2.0]]


def pair_score_interval(pair_sums, z=1.96):
    """95% normal interval on the mean pair score in [0, 1].

    Games that share an opening are dependent, so the sample size is the
    number of pairs, not the number of games.
    """
    n = len(pair_sums)
    if n == 0:
        return 0.5, 0.0, 1.0
    scores = [total / 2.0 for total in pair_sums]
    mean = sum(scores) / n
    if n == 1:
        return mean, 0.0, 1.0
    var = sum((s - mean) ** 2 for s in scores) / (n - 1)
    half = z * math.sqrt(var / n)
    return mean, max(mean - half, 0.0), min(mean + half, 1.0)


def summarise(results, first):
    w = sum(1 for r in results if r["points"][first] == 1)
    d = sum(1 for r in results if r["points"][first] == 0.5)
    l = sum(1 for r in results if r["points"][first] == 0)
    n = len(results)
    score = (w + d / 2) / n if n else 0.5
    lo, hi = score_interval(score, n)
    pairs = pair_point_sums(results, first)
    pair_mean, pair_lo, pair_hi = pair_score_interval(pairs)
    return {"games": n, "wins": w, "draws": d, "losses": l, "score": score,
            "score_95ci": [lo, hi],
            "elo": elo_from_score(score), "elo_95ci": [elo_from_score(lo), elo_from_score(hi)],
            "pairs": len(pairs),
            "pentanomial": pentanomial_counts(pairs),
            "pair_score": pair_mean,
            "pair_score_95ci": [pair_lo, pair_hi],
            "pair_elo": elo_from_score(pair_mean),
            "pair_elo_95ci": [elo_from_score(pair_lo), elo_from_score(pair_hi)],
            "errors": sum(1 for r in results if r["reason"].startswith("error")),
            "adjudicated": sum(1 for r in results if r["reason"].startswith("adjudicated"))}


def load_openings(path, count, seed):
    if path:
        openings = []
        with open(path) as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" in line:
                    name, moves = line.split(":", 1)
                    openings.append((name.strip(), moves.strip()))
                else:
                    openings.append(("opening-%d" % (len(openings) + 1), line))
    else:
        openings = list(OPENINGS)
    if seed is not None:
        rng = __import__("random").Random(seed)
        rng.shuffle(openings)
    if count is not None:
        openings = openings[:count]
    return openings


def write_pgn(path, results, first, second, movetime):
    with open(path, "w") as f:
        for i, game in enumerate(results, 1):
            f.write('[Event "chess-engine match"]\n')
            f.write('[Site "local"]\n')
            f.write('[Round "%d"]\n' % i)
            f.write('[White "%s"]\n' % game["white"])
            f.write('[Black "%s"]\n' % game["black"])
            f.write('[Result "%s"]\n' % game["result"])
            f.write('[Opening "%s"]\n' % game["opening"])
            f.write('[TimeControl "%s"]\n' % movetime)
            f.write('[Termination "%s"]\n' % game["reason"])
            f.write('[PlyCount "%d"]\n\n' % game["plies"])
            tokens = game["moves"].split()
            line = []
            for n, uci in enumerate(tokens):
                if n % 2 == 0:
                    line.append("%d." % (n // 2 + 1))
                line.append(uci)
            f.write(" ".join(line) + " %s\n\n" % game["result"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engines", nargs=2, default=["v3", "v2"], metavar="ENGINE",
                    help="v3 (working tree), v2 (frozen), v1 (original), rev:<commit>, "
                         "uci:<engine> or ext:<uci-binary>, optionally followed by "
                         "|module.NAME=value overrides")
    ap.add_argument("--movetime", type=float, default=0.3, help="seconds per move")
    ap.add_argument("--openings", type=int, default=len(OPENINGS),
                    help="use the first N openings (each played with both colours)")
    ap.add_argument("--openings-file", metavar="PATH",
                    help="optional opening suite: 'Name: e2e4 e7e5' or bare UCI moves")
    ap.add_argument("--games", type=int,
                    help="target game count; repeats the opening suite as needed")
    ap.add_argument("--seed", type=int, help="shuffle openings with this seed")
    ap.add_argument("--workers", type=int, default=1,
                    help="opening pairs to play at once (default 1)")
    ap.add_argument("--max-plies", type=int, default=300)
    ap.add_argument("--json", metavar="PATH")
    ap.add_argument("--pgn", metavar="PATH")
    args = ap.parse_args()
    if args.workers < 1:
        raise SystemExit("--workers must be at least 1")

    first, second = args.engines
    openings = load_openings(args.openings_file, args.openings, args.seed)
    if not openings:
        raise SystemExit("no openings to play")
    target_pairs = (args.games + 1) // 2 if args.games else len(openings)
    # Resolve revision engines once so every worker reads the same extract.
    resolve_engine(first)
    resolve_engine(second)
    jobs = []
    for pair_index in range(target_pairs):
        name, line = openings[pair_index % len(openings)]
        jobs.append((pair_index, name, line, first, second, args.movetime, args.max_plies))

    results = []
    fallbacks = {first: 0, second: 0}
    started = time.time()
    workers = min(args.workers, len(jobs))
    if workers == 1:
        finished = map(play_pair, jobs)
        pool = None
    else:
        pool = multiprocessing.get_context("spawn").Pool(workers)
        finished = pool.imap_unordered(play_pair, jobs)
    try:
        by_pair = {}
        for pair_index, pair_results, pair_fallbacks in finished:
            by_pair[pair_index] = pair_results
            for key, count in pair_fallbacks.items():
                fallbacks[key] = fallbacks.get(key, 0) + count
            for game in pair_results:
                print("%-14s %s-%s  %-7s %-26s %3d plies  think %s %.2fs / %s %.2fs" % (
                    game["opening"], game["white"], game["black"], game["result"],
                    game["reason"], game["plies"],
                    first, game["avg_think_s"][first],
                    second, game["avg_think_s"][second]), flush=True)
        for pair_index in range(target_pairs):
            results.extend(by_pair[pair_index])
    finally:
        if pool is not None:
            pool.close()
            pool.join()

    summary = summarise(results, first)
    summary["adapter_fallbacks"] = fallbacks
    print("\n%s vs %s: +%d =%d -%d  (%d games, %d errors, %d adjudicated)" % (
        first, second, summary["wins"], summary["draws"], summary["losses"],
        summary["games"], summary["errors"], summary["adjudicated"]))
    print("score %.3f (95%% CI %.3f-%.3f)  Elo %+.0f  95%% CI [%+.0f, %+.0f]" % (
        summary["score"], summary["score_95ci"][0], summary["score_95ci"][1],
        summary["elo"], summary["elo_95ci"][0], summary["elo_95ci"][1]))
    print("paired score %.3f (95%% CI %.3f-%.3f)  pentanomial %s" % (
        summary["pair_score"], summary["pair_score_95ci"][0], summary["pair_score_95ci"][1],
        summary["pentanomial"]))
    print("adapter fallbacks:", summary["adapter_fallbacks"])
    print("wall time %.0f s" % (time.time() - started))

    if args.pgn:
        write_pgn(args.pgn, results, first, second, args.movetime)
        print("wrote", args.pgn)
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"settings": vars(args), "machine": {
                "python": platform.python_version(), "platform": platform.platform(),
                "cpu_count": os.cpu_count()},
                "summary": summary, "games": results}, f, indent=2, default=str)
            f.write("\n")


if __name__ == "__main__":
    main()
