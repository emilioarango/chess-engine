#!/usr/bin/env python3
"""bench.py: repeatable search benchmark.

Runs a fixed set of positions at a fixed depth and records, per position:
best move, nodes searched, wall time and nodes per second, plus the machine
and Python version. Timed results vary by machine and load. Compare only
runs made on the same machine.

Usage:
    python -B bench.py                         # working tree (v3), depth 4
    python -B bench.py --engine v2             # frozen v2 in baseline/v2
    python -B bench.py --engine v1             # frozen original in baseline/v1
    python -B bench.py --depth 3 --repeat 5
    python -B bench.py --json bench/results/v2-phase0-py313.json

Method:
  * Each engine runs in its own subprocess with its directory first on
    sys.path, so v1's and v2's modules (both named `board`, `moves`, ...)
    never mix.
  * Timing pass: the engine's public `find_best_move(board, depth)` is called
    with its stdout discarded. Best of N repeats is reported, because the
    minimum is the least noisy estimate of the true cost on a shared machine.
  * Node pass (untimed): `search._alpha_beta` is wrapped from outside to count
    calls, so the original engine needs no edits and the wrapper's overhead
    never lands in the timing. If the engine has its own `search.nodes`
    counter, the two counts must agree, or the benchmark fails loudly.
"""

import argparse
import contextlib
import io
import json
import os
import platform
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINES = {
    "v3": ROOT,
    "v2": os.path.join(ROOT, "baseline", "v2"),
    "v1": os.path.join(ROOT, "baseline", "v1"),
}

# Fixed benchmark set. Do not change it casually: results are only comparable
# across runs that use the same positions and depth.
POSITIONS = [
    ("startpos", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),
    ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"),
    ("position3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"),
    ("position4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"),
    ("position5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"),
    ("sicilian", "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"),
    ("qgd", "rnbqkb1r/ppp2ppp/4pn2/3p4/2PP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 2 4"),
    ("backrank", "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"),
]


# ── Worker (runs inside the engine's subprocess) ───────────────────────────────

def _worker(engine_dir, depth, repeat):
    sys.path.insert(0, engine_dir)
    import board as board_mod
    import search as search_mod

    results = []
    for name, fen in POSITIONS:
        # Timing pass. Each search starts from a fresh state (cleared
        # transposition table etc., if the engine has any) so repeats are
        # identical and positions don't help each other.
        best_time, move = None, None
        for _ in range(repeat):
            if hasattr(search_mod, "new_game"):
                search_mod.new_game()
            b = board_mod.Board(fen)
            with contextlib.redirect_stdout(io.StringIO()):
                t0 = time.perf_counter()
                m = search_mod.find_best_move(b, depth)
                elapsed = time.perf_counter() - t0
            uci = m.to_algebraic() if m else None
            if move is not None and uci != move:
                raise RuntimeError("non-deterministic move in %s" % name)
            move = uci
            if best_time is None or elapsed < best_time:
                best_time = elapsed

        # Node pass (untimed). Recursive calls look up the module global
        # `_alpha_beta`, so replacing it counts every node.
        original = search_mod._alpha_beta
        count = [0]

        def counting(*args, **kwargs):
            count[0] += 1
            return original(*args, **kwargs)

        search_mod._alpha_beta = counting
        try:
            if hasattr(search_mod, "new_game"):
                search_mod.new_game()
            b = board_mod.Board(fen)
            with contextlib.redirect_stdout(io.StringIO()):
                m = search_mod.find_best_move(b, depth)
        finally:
            search_mod._alpha_beta = original
        if (m.to_algebraic() if m else None) != move:
            raise RuntimeError("node pass chose a different move in %s" % name)
        nodes = count[0]
        internal = getattr(search_mod, "nodes", None)
        if internal is not None and internal != nodes:
            raise RuntimeError("search.nodes=%s but wrapper counted %s in %s"
                               % (internal, nodes, name))
        # Quiescence positions (v2 Phase 3+) are counted separately by the
        # engine; v1 has none. Nodes per second uses the total.
        qnodes = getattr(search_mod, "qnodes", 0)
        total = nodes + qnodes

        results.append({
            "name": name, "fen": fen, "move": move, "nodes": nodes,
            "qnodes": qnodes, "total_nodes": total,
            "time_s": round(best_time, 4),
            "nps": int(total / best_time) if best_time > 0 else None,
            "internal_counter": internal is not None,
        })
    json.dump(results, sys.stdout)


# ── Driver ─────────────────────────────────────────────────────────────────────

def machine_info():
    cpu = platform.processor() or "unknown"
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    return {
        "cpu": cpu,
        "cores": os.cpu_count(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
    }


def git_commit():
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def run(engine, depth, repeat):
    proc = subprocess.run(
        [sys.executable, "-B", os.path.abspath(__file__), "--worker",
         ENGINES[engine], str(depth), str(repeat)],
        cwd=ENGINES[engine], capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit("benchmark worker failed:\n" + proc.stderr)
    return json.loads(proc.stdout)


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        _worker(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
        return

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", choices=sorted(ENGINES), default="v3")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--json", metavar="PATH", help="also write results as JSON")
    args = ap.parse_args()
    if args.depth < 1 or args.repeat < 1:
        ap.error("--depth and --repeat must be at least 1")

    results = run(args.engine, args.depth, args.repeat)
    total_nodes = sum(r.get("total_nodes", r["nodes"]) for r in results)
    total_time = sum(r["time_s"] for r in results)
    report = {
        "engine": args.engine, "depth": args.depth, "repeat": args.repeat,
        "commit": git_commit(), "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "machine": machine_info(), "positions": results,
        "total": {"nodes": total_nodes, "time_s": round(total_time, 3),
                  "nps": int(total_nodes / total_time) if total_time else None},
    }

    m = report["machine"]
    print("engine=%s depth=%d best-of-%d commit=%s" % (args.engine, args.depth,
                                                       args.repeat, report["commit"]))
    print("%s, %s cores, %s, Python %s" % (m["cpu"], m["cores"], m["os"], m["python"]))
    print("%-10s %-6s %9s %9s %9s %9s" % ("position", "move", "nodes", "qnodes",
                                          "time(s)", "nps"))
    for r in results:
        print("%-10s %-6s %9d %9d %9.3f %9d" % (r["name"], r["move"], r["nodes"],
                                                r["qnodes"], r["time_s"], r["nps"]))
    t = report["total"]
    print("%-10s %-6s %9s %9d %9.3f %9d" % ("TOTAL", "", "", t["nodes"], t["time_s"],
                                            t["nps"]))
    print("(nodes: full-width positions; qnodes: quiescence positions; "
          "TOTAL and nps count both)")

    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        print("wrote", args.json)


if __name__ == "__main__":
    main()
