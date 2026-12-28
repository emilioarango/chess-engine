#!/usr/bin/env python3
"""Extended engine report: bench, timed tactics, depth, fallbacks, memory.

Writes one JSON document with enough machine and configuration metadata to
reproduce the run. Timed numbers vary by machine; node counts do not.

    python3 -B tools/report.py --engine v2 --json bench/results/v2-baseline.json
    python3 -B tools/report.py --engine v3 --json bench/results/v3-current.json
"""

import argparse
import json
import os
import platform
import resource
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bench import POSITIONS, machine_info, git_commit  # noqa: E402

ENGINES = {
    "v3": ROOT,
    "v2": os.path.join(ROOT, "baseline", "v2"),
    "v1": os.path.join(ROOT, "baseline", "v1"),
}


def rss_kb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def run_bench(engine, depth, repeat):
    out = os.path.join(ROOT, "bench", "results", "_report-bench-tmp.json")
    cmd = [sys.executable, "-B", os.path.join(ROOT, "bench.py"),
           "--engine", engine, "--depth", str(depth), "--repeat", str(repeat),
           "--json", out]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("bench failed:\n" + proc.stdout + proc.stderr)
    with open(out) as f:
        data = json.load(f)
    os.remove(out)
    return data, proc.stdout


def _worker(engine_dir):
    """Run timed searches inside one engine tree and print JSON."""
    sys.path.insert(0, engine_dir)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import board as board_mod
    import search as search_mod
    from tactics import SUITE

    peak = rss_kb()
    errors = 0
    timed = []
    for limit in (0.05, 0.1, 0.3, 1.0):
        depths, fallbacks, overs = [], 0, []
        for _, fen in POSITIONS:
            if hasattr(search_mod, "new_game"):
                search_mod.new_game()
            board = board_mod.Board(fen)
            t0 = time.perf_counter()
            try:
                if hasattr(search_mod, "search_position"):
                    result = search_mod.search_position(board, movetime=limit)
                    depth = result.depth
                    move = result.move
                else:
                    move = search_mod.find_best_move(board, 3)
                    depth = 3
            except Exception:
                errors += 1
                continue
            elapsed = time.perf_counter() - t0
            overs.append(elapsed - limit)
            depths.append(depth)
            if depth == 0:
                fallbacks += 1
            if move is None or board.to_fen() != fen:
                errors += 1
            peak = max(peak, rss_kb())
        timed.append({
            "movetime_s": limit,
            "avg_depth": statistics.mean(depths) if depths else None,
            "depths": depths,
            "fallbacks": fallbacks,
            "positions": len(POSITIONS),
            "mean_overshoot_ms": statistics.mean(overs) * 1000 if overs else None,
            "max_overshoot_ms": max(overs) * 1000 if overs else None,
        })

    tactics_time = []
    if hasattr(search_mod, "search_position"):
        for limit in (0.2, 1.0):
            solved, times, misses = 0, [], []
            for name, fen, kind, n, solutions in SUITE:
                search_mod.new_game()
                board = board_mod.Board(fen)
                t0 = time.perf_counter()
                result = search_mod.search_position(board, movetime=limit)
                elapsed = time.perf_counter() - t0
                times.append(elapsed)
                move = result.move.to_algebraic() if result.move else None
                ok = move in solutions
                solved += int(ok)
                if not ok:
                    misses.append({"name": name, "move": move, "depth": result.depth})
                peak = max(peak, rss_kb())
            tactics_time.append({
                "movetime_s": limit,
                "solved": solved,
                "total": len(SUITE),
                "mean_time_s": statistics.mean(times),
                "misses": misses,
            })

    json.dump({"timed_search": timed, "tactics_at_time": tactics_time,
               "peak_rss_kb": peak, "errors": errors}, sys.stdout)


def run_worker(engine_dir):
    proc = subprocess.run(
        [sys.executable, "-B", os.path.abspath(__file__), "--worker", engine_dir],
        cwd=engine_dir, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("report worker failed:\n" + proc.stderr)
    return json.loads(proc.stdout)


def tactics_fixed_depth():
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(ROOT, "tools", "tactics.py")],
        cwd=ROOT, capture_output=True, text=True)
    return {"stdout": proc.stdout, "returncode": proc.returncode}


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        _worker(sys.argv[2])
        return

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", choices=sorted(ENGINES), default="v3")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--json", metavar="PATH")
    args = ap.parse_args()

    bench, bench_text = run_bench(args.engine, args.depth, args.repeat)
    worker = run_worker(ENGINES[args.engine])
    report = {
        "engine": args.engine,
        "commit": git_commit(),
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "machine": machine_info(),
        "python": platform.python_version(),
        "settings": {"depth": args.depth, "repeat": args.repeat},
        "bench": bench,
        "timed_search": worker["timed_search"],
        "tactics_fixed_depth": tactics_fixed_depth() if args.engine == "v3" else None,
        "tactics_at_time": worker["tactics_at_time"],
        "peak_rss_kb": worker["peak_rss_kb"],
        "errors": worker["errors"],
    }
    print(bench_text)
    print("timed search:")
    for row in worker["timed_search"]:
        print("  %.2fs  avg depth %.2f  fallbacks %d/%d  max overshoot %.1f ms" % (
            row["movetime_s"], row["avg_depth"] or 0, row["fallbacks"],
            row["positions"], row["max_overshoot_ms"] or 0))
    print("tactics at time:")
    for row in worker["tactics_at_time"]:
        print("  %.2fs  %d/%d  mean %.3fs" % (
            row["movetime_s"], row["solved"], row["total"], row["mean_time_s"]))
    print("peak rss %d kB  errors %d" % (worker["peak_rss_kb"], worker["errors"]))
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        print("wrote", args.json)


if __name__ == "__main__":
    main()
