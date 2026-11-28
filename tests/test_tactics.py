"""Tactical suite: solutions verified by independent brute-force solvers,
and the engine must find them."""

import os
import sys
import unittest

from helpers import (ROOT, Board, material_balance, material_solutions, mate_in,
                     mate_solutions)

sys.path.insert(0, os.path.join(ROOT, "tools"))
import tactics  # noqa: E402
import search  # noqa: E402

MINOR_PIECE = 300


class TacticsSuiteTest(unittest.TestCase):
    def test_solutions_are_verified(self):
        for name, fen, kind, n, solutions in tactics.SUITE:
            with self.subTest(name=name):
                board = Board(fen)
                if kind == "mate":
                    self.assertEqual(mate_in(board, n), n)           # exactly mate in n
                    self.assertEqual(mate_solutions(board, n), solutions)
                else:
                    best, found = material_solutions(board, n)
                    gain = best - material_balance(board)
                    if board.turn == 'b':
                        gain = -gain
                    self.assertGreaterEqual(gain, MINOR_PIECE)       # a real tactic
                    self.assertEqual(found, solutions)

    def test_engine_solves_suite(self):
        for name, fen, kind, n, solutions in tactics.SUITE:
            with self.subTest(name=name):
                search.new_game()
                result = search.search_position(Board(fen),
                                                 depth=tactics.required_depth(kind, n))
                self.assertIn(result.move.to_algebraic(), solutions)


if __name__ == "__main__":
    unittest.main()
