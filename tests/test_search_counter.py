"""search.nodes must equal the number of positions the search visits.

The counter feeds every nodes-per-second figure in the benchmarks, so it is
checked against an independent count taken by wrapping _alpha_beta.
"""

import contextlib
import io
import unittest

from helpers import Board
import search


class NodeCounterTest(unittest.TestCase):
    def test_counter_matches_external_count(self):
        original = search._alpha_beta
        calls = [0]

        def counting(*args, **kwargs):
            calls[0] += 1
            return original(*args, **kwargs)

        search._alpha_beta = counting
        try:
            for fen in (Board.STARTING_FEN,
                        "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"):
                with self.subTest(fen=fen):
                    calls[0] = 0
                    with contextlib.redirect_stdout(io.StringIO()):
                        search.find_best_move(Board(fen), 3)
                    self.assertGreater(search.nodes, 0)
                    self.assertEqual(search.nodes, calls[0])
        finally:
            search._alpha_beta = original

    def test_counter_resets_between_searches(self):
        with contextlib.redirect_stdout(io.StringIO()):
            search.find_best_move(Board(), 2)
            first = search.nodes
            search.find_best_move(Board(), 2)
        self.assertEqual(search.nodes, first)


if __name__ == "__main__":
    unittest.main()
