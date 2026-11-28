#!/usr/bin/env python3
"""tools/tactics.py: a small tactical test set with independently verified
solutions.

Solutions were not taken from the engine. They come from two brute-force
solvers in tests/helpers.py that share no code with the search:
  mate      mate_solutions(): every first move that forces checkmate in
            at most n moves, by exhaustive search.
  material  material_solutions(): full-width minimax on plain material
            (P=1 N=B=3 R=5 Q=9, no positional terms, no pruning) to the
            given depth; the solutions are the first moves reaching the
            best value, and that value must win at least a minor piece.
tests/test_tactics.py re-derives every solution set with those solvers.

    python -B tools/tactics.py                 # depth = what each needs
    python -B tools/tactics.py --movetime 1    # timed instead
"""

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# (name, FEN, kind, n (mate: moves; material: plies searched), solutions)
SUITE = [
    ("back-rank mate", "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "mate", 1, {"d1d8"}),
    ("smothered mate", "6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", "mate", 1, {"g5f7"}),
    ("scholar's mate", "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
     "mate", 1, {"f3f7"}),
    ("fool's mate (Black)", "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2",
     "mate", 1, {"d8h4"}),
    ("queen mate, not stalemate", "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "mate", 1, {"f1f8"}),
    ("Arabian mate", "7k/7p/5N2/8/8/8/8/6RK w - - 0 1", "mate", 1, {"g1g8"}),
    ("queen + rook mate (Black)", "6k1/8/8/8/8/1q6/r7/7K b - - 0 1", "mate", 1,
     {"b3b1", "b3d1"}),
    ("rook mate in 2", "k7/8/2K5/8/8/8/8/7R w - - 0 1", "mate", 2, {"c6b6", "c6c7"}),
    ("rook ladder in 2", "7k/8/8/8/8/8/R7/1R4K1 w - - 0 1", "mate", 2, {"a2a7", "b1b7"}),
    ("queen mate in 2", "k7/8/8/1K6/8/8/8/4Q3 w - - 0 1", "mate", 2, {"b5b6"}),
    ("rook mate in 3 (a)", "1k6/8/8/2K5/8/8/8/7R w - - 0 1", "mate", 3, {"c5b6", "c5c6"}),
    ("rook mate in 3 (b)", "2k5/8/8/2K5/8/8/8/7R w - - 0 1", "mate", 3, {"c5c6"}),
    ("knight fork", "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "material", 3, {"b5c7"}),
    ("knight fork (Black)", "4k3/8/8/8/1n6/8/8/R3K3 b - - 0 1", "material", 3, {"b4c2"}),
    ("bishop skewer", "8/2q5/8/4k3/8/8/8/K5B1 w - - 0 1", "material", 3, {"g1h2"}),
    ("free rook", "4k3/8/8/4r3/8/8/3P4/4R1K1 w - - 0 1", "material", 3, {"e1e5"}),
    ("hanging queen", "4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", "material", 1, {"d1d5"}),
]


def required_depth(kind, n):
    """Plies the full-width search needs to see the solution."""
    return 2 * n - 1 if kind == "mate" else n


def main():
    from board import Board
    import search

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--movetime", type=float, help="seconds per position (default: fixed depth)")
    args = ap.parse_args()

    solved = 0
    for name, fen, kind, n, solutions in SUITE:
        search.new_game()
        board = Board(fen)
        t0 = time.perf_counter()
        if args.movetime:
            result = search.search_position(board, movetime=args.movetime)
        else:
            result = search.search_position(board, depth=required_depth(kind, n))
        move = result.move.to_algebraic()
        ok = move in solutions
        solved += ok
        print("%-28s %-5s %-6s depth %2d  %.2fs  %s" % (
            name, "ok" if ok else "MISS", move, result.depth, time.perf_counter() - t0,
            "" if ok else "(solutions: %s)" % ", ".join(sorted(solutions))))
    print("solved %d / %d" % (solved, len(SUITE)))


if __name__ == "__main__":
    main()
