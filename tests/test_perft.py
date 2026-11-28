"""Perft regression tests.

Expected node counts are the published reference values for these positions
(Chess Programming Wiki, "Perft Results"). They must never be edited to make
a test pass; a mismatch means move generation or make/undo is wrong.
"""

import unittest

from helpers import Board, perft, snapshot

PERFT_CASES = [
    # (name, FEN, depth, expected nodes)
    ("startpos",
     "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281),
    ("kiwipete",
     "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("position3",
     "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 4, 43238),
    ("position4",
     "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 3, 9467),
    ("position5",
     "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 3, 62379),
]


class PerftTest(unittest.TestCase):
    def test_perft(self):
        for name, fen, depth, expected in PERFT_CASES:
            with self.subTest(position=name, depth=depth):
                board = Board(fen)
                before = snapshot(board)
                self.assertEqual(perft(board, depth), expected)
                # Perft makes and undoes every move; the root must be untouched.
                self.assertEqual(snapshot(board), before)


if __name__ == "__main__":
    unittest.main()
