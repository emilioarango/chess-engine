"""Static exchange evaluation on positions with known capture outcomes."""

import unittest

from helpers import Board, get_legal_moves, snapshot
from see import see


def move_named(board, uci):
    for move in get_legal_moves(board):
        if move.to_algebraic() == uci:
            return move
    raise AssertionError("%s not legal in %s" % (uci, board.to_fen()))


class SeeTest(unittest.TestCase):
    def test_undefended_pawn_is_won(self):
        board = Board("4k3/8/8/3p4/8/8/8/3QK3 w - - 0 1")
        self.assertEqual(see(board, move_named(board, "d1d5")), 100)

    def test_defended_pawn_loses_the_queen(self):
        board = Board("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1")
        self.assertLess(see(board, move_named(board, "d1d5")), 0)

    def test_undefended_rook_is_won(self):
        board = Board("4k3/8/8/3r4/8/8/8/3RK3 w - - 0 1")
        self.assertEqual(see(board, move_named(board, "d1d5")), 500)

    def test_king_recaptures_undefended_queen(self):
        board = Board("4k3/4p3/8/8/8/8/8/4QK2 w - - 0 1")
        self.assertEqual(see(board, move_named(board, "e1e7")), -800)

    def test_king_cannot_recapture_onto_a_defended_square(self):
        # Bishop on c5 protects e7, so Kxe7 would be illegal.
        board = Board("4k3/4p3/8/2B5/8/8/8/4QK2 w - - 0 1")
        self.assertEqual(see(board, move_named(board, "e1e7")), 100)

    def test_see_restores_the_board(self):
        board = Board("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1")
        before = snapshot(board)
        see(board, move_named(board, "d1d5"))
        self.assertEqual(snapshot(board), before)


if __name__ == "__main__":
    unittest.main()
