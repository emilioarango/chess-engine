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

    def test_stalemate_after_capture_is_a_draw(self):
        # Qxg6 takes the last black pawn and stalemates. The engine must
        # not treat that capture as winning a pawn.
        fen = "7k/5Q2/6p1/8/8/8/8/6K1 w - - 0 1"
        board = Board(fen)
        result = search_position(board, depth=2)
        self.assertIsNotNone(result.move)
        self.assertNotEqual(result.move.to_algebraic(), "f7g6")
        self.assertEqual(board.to_fen(), fen)
        board.make_move({m.to_algebraic(): m for m in __import__("moves").get_legal_moves(board)}["f7g6"])
        self.assertEqual(search._quiesce(board, -INF, INF, maximising=False, ply=1), 0)

    def test_quiet_underpromotion_is_generated(self):
        from moves import get_legal_captures
        board = Board("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
        promotions = {m.to_algebraic() for m in get_legal_captures(board)}
        self.assertIn("e7e8n", promotions)
        self.assertIn("e7e8q", promotions)

    def test_node_accounting(self):
        board = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        result = search_position(board, depth=2)
        self.assertGreater(search.qnodes, 0)
        self.assertEqual(result.nodes, search.nodes + search.qnodes)


if __name__ == "__main__":
    unittest.main()
