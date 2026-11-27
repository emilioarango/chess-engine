"""Fast move-generation helpers must agree exactly with the slow, obvious versions."""

import unittest

from helpers import Board, get_legal_moves
from moves import has_legal_move, is_in_check

POSITIONS = [
    Board.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",          # stalemate
    "R5k1/8/6K1/8/8/8/8/8 b - - 0 1",          # checkmate
]


def walk(board, depth, visit):
    """Call visit(board) on every position of the legal tree up to depth."""
    visit(board)
    if depth == 0:
        return
    for move in get_legal_moves(board):
        board.make_move(move)
        walk(board, depth - 1, visit)
        board.undo_move()


class HasLegalMoveTest(unittest.TestCase):
    def test_matches_full_generation(self):
        checked = [0]

        def visit(board):
            checked[0] += 1
            self.assertEqual(has_legal_move(board), bool(get_legal_moves(board)),
                             board.to_fen())

        for fen in POSITIONS:
            walk(Board(fen), 2, visit)
        self.assertEqual(checked[0], 4519)   # every node of every depth-2 tree visited

    def test_terminal_positions(self):
        self.assertFalse(has_legal_move(Board(POSITIONS[5])))
        self.assertFalse(has_legal_move(Board(POSITIONS[6])))
        self.assertTrue(is_in_check(Board(POSITIONS[6]), 'b'))


if __name__ == "__main__":
    unittest.main()
