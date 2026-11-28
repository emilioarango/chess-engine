#!/usr/bin/env python3
"""tools/overshoot.py: measure how far timed searches run past their limit.

Runs search_position(movetime=T) on the fixed benchmark positions for each
T and reports overshoot = elapsed - T (mean, worst), and the depth reached.
Elapsed time is measured by the caller around the whole call, so it
includes board restoration after the timeout. Results vary by machine.

    python -B tools/overshoot.py                 # T = 0.1, 0.5, 1.0 s
    python -B tools/overshoot.py --times 0.05 2 --repeat 3
"""

import argparse
import os
import platform
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bench import POSITIONS, machine_info  # noqa: E402
from board import Board  # noqa: E402
import search  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--times", type=float, nargs="+", default=[0.1, 0.5, 1.0])
    ap.add_argument("--repeat", type=int, default=2)
    args = ap.parse_args()

    m = machine_info()
    print("%s, %s cores, Python %s" % (m["cpu"], m["cores"], platform.python_version()))
    print("%8s %6s %12s %12s %10s" % ("limit(s)", "runs", "mean over ms", "max over ms", "depths"))
    worst = 0.0
    for limit in args.times:
        overs, depths = [], []
        for _ in range(args.repeat):
            for _, fen in POSITIONS:
                if hasattr(search, "new_game"):
                    search.new_game()
                board = Board(fen)
                t0 = time.perf_counter()
                result = search.search_position(board, movetime=limit)
                elapsed = time.perf_counter() - t0
                assert result.move is not None and board.to_fen() == fen
                overs.append(elapsed - limit)
                depths.append(result.depth)
        worst = max(worst, max(overs))
        print("%8g %6d %12.1f %12.1f %10s" % (limit, len(overs), statistics.mean(overs) * 1000,
                                             max(overs) * 1000,
                                             "%d-%d" % (min(depths), max(depths))))
    print("worst overshoot: %.1f ms" % (worst * 1000))


if __name__ == "__main__":
    main()
