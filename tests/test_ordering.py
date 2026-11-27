"""Move ordering: TT move, captures, promotions, killers, history."""

import unittest

from helpers import Board, get_legal_moves
import search
from search import _is_quiet, _move_key, _order_search_moves, _record_cutoff

KIWIPETE = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"


def by_uci(board):
    return {m.to_algebraic(): m for m in get_legal_moves(board)}


class OrderingTest(unittest.TestCase):
    def setUp(self):
        search.new_game()

    def order(self, board, ply=5, tt_move=None):
        return [m.to_algebraic()
                for m in _order_search_moves(board, get_legal_moves(board), ply, tt_move)]

    def test_tt_move_first_even_if_quiet(self):
        board = Board(KIWIPETE)
        tt = _move_key(by_uci(board)["a2a3"])
        self.assertEqual(self.order(board, tt_move=tt)[0], "a2a3")

    def test_captures_by_victim_then_quiet(self):
        board = Board(KIWIPETE)
        order = self.order(board)
        captures = [u for u in order if not _is_quiet(board, by_uci(board)[u])]
        self.assertEqual(order[:len(captures)], captures)       # captures lead
        # Most valuable victim first: Bxa6 / Nxf7 / Qxf6 etc. take bishops,
        # pawns and knights; the first capture must take the biggest victim.
        self.assertIn(order[0], {"e2a6", "d2a6", "e5d7", "f3f6"})

    def test_killers_before_other_quiet_moves_history_next(self):
        board = Board(Board.STARTING_FEN)
        moves = by_uci(board)
        _record_cutoff(board, moves["g2g3"], ply=5, depth=1)    # older killer
        _record_cutoff(board, moves["h2h4"], ply=5, depth=1)    # newest killer
        for _ in range(3):
            _record_cutoff(board, moves["b2b3"], ply=7, depth=4)  # killer at ply 7 only; history everywhere
        order = self.order(board, ply=5)
        # Newest killer, older killer (both outrank any history score), then
        # the move with the most history.
        self.assertEqual(order[:3], ["h2h4", "g2g3", "b2b3"])

    def test_en_passant_is_a_capture(self):
        board = Board("rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3")
        self.assertFalse(_is_quiet(board, by_uci(board)["e5f6"]))
        self.assertTrue(_is_quiet(board, by_uci(board)["e5e6"]))

    def test_promotion_ordering(self):
        board = Board("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1")
        order = self.order(board)
        self.assertEqual(order[0], "b7b8q")
        self.assertEqual(set(order[:4]), {"b7b8q", "b7b8r", "b7b8b", "b7b8n"})

    def test_history_is_bounded(self):
        board = Board(Board.STARTING_FEN)
        move = by_uci(board)["e2e4"]
        for _ in range(500):
            _record_cutoff(board, move, ply=1, depth=20)
        self.assertLessEqual(max(search._history['w'].values()), search.HISTORY_MAX)


if __name__ == "__main__":
    unittest.main()
