"""Quiescence search: no horizon blunders, no stand pat in check."""

import unittest

from helpers import Board
import search
from search import INF, MATE, search_position
from evaluate import evaluate


class QuiescenceTest(unittest.TestCase):
    def test_does_not_grab_defended_pawn_at_horizon(self):
        # Qxd5 wins a pawn on the next ply but loses the queen to cxd5.
        # A depth-1 search without quiescence sees only the pawn.
        board = Board("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1")
        result = search_position(board, depth=1)
        self.assertNotEqual(result.move.to_algebraic(), "d1d5")

    def test_still_takes_free_material(self):
        board = Board("4k3/8/8/3p4/8/8/8/3QK3 w - - 0 1")     # d5 undefended
        self.assertEqual(search_position(board, depth=1).move.to_algebraic(), "d1d5")

    def test_no_stand_pat_when_in_check(self):
        # Black is in check from Nf6, which also forks the queen on d7.
        # Material says Black is far ahead, so standing pat would score the
        # position as winning for Black. Every evasion loses the queen.
        # (The a2 pawn keeps White winning: K+N v K alone would be a dead draw.)
        board = Board("6k1/3q4/5N2/8/8/8/P7/6K1 b - - 0 1")
        self.assertLess(evaluate(board), 0)                   # static: Black better
        score = search._quiesce(board, -INF, INF, maximising=False, ply=1)
        self.assertGreater(score, 0)                          # searched: White better

    def test_checkmate_found_in_quiescence(self):
        board = Board("R5k1/8/6K1/8/8/8/8/8 b - - 0 1")       # Black is mated
        self.assertEqual(search._quiesce(board, -INF, INF, maximising=False, ply=3),
                         MATE - 3)

    def test_node_accounting(self):
        board = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        result = search_position(board, depth=2)
        self.assertGreater(search.qnodes, 0)
        self.assertEqual(result.nodes, search.nodes + search.qnodes)


if __name__ == "__main__":
    unittest.main()
