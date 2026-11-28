"""Mate scoring and "always return a legal move" regression tests.

Expected mate distances come from tests.helpers.mate_in, a brute-force
solver that shares no code with the search, and are also asserted below so
the positions themselves are proven to be what the tests claim.
"""

import contextlib
import io
import unittest

from helpers import Board, get_legal_moves, mate_in
import search
from search import MATE, search_position

# (FEN, solver result for the side to move)
MATE_CASES = [
    ("6k1/8/6K1/8/8/8/8/R7 w - - 0 1", 1),     # White mates in 1 (a1a8)
    ("k7/8/2K5/8/8/8/8/7R w - - 0 1", 2),      # White mates in 2
    ("7k/5K2/8/8/8/8/8/R7 b - - 0 1", -1),     # Black is mated in 1 (v1 returned None)
    ("k7/8/2K5/8/8/8/8/7R b - - 0 1", -2),     # Black is mated in 2
]


def expected_white_score(fen, n):
    """Search score (White's perspective) for the solver's mate distance."""
    # Mating in n moves ends at ply 2n-1; being mated in n ends at ply 2n.
    if n > 0:
        mover_score = MATE - (2 * n - 1)
    else:
        mover_score = -(MATE - 2 * (-n))
    return mover_score if " w " in fen else -mover_score


class MateScoreTest(unittest.TestCase):
    def test_positions_are_what_they_claim(self):
        for fen, n in MATE_CASES:
            with self.subTest(fen=fen):
                self.assertEqual(mate_in(Board(fen), 3), n)

    def test_mate_scores_match_solver(self):
        for fen, n in MATE_CASES:
            needed = 2 * abs(n) - 1 if n > 0 else 2 * abs(n)
            for depth in range(needed, 5):
                with self.subTest(fen=fen, depth=depth):
                    board = Board(fen)
                    result = search_position(board, depth)
                    self.assertIsNotNone(result.move)
                    self.assertEqual(result.score, expected_white_score(fen, n))

    def test_v1_none_bug_repro(self):
        # Every Black move allows mate; v1 returned None here at depth 3.
        for depth in range(1, 5):
            with self.subTest(depth=depth):
                board = Board("7k/5K2/8/8/8/8/8/R7 b - - 0 1")
                self.assertEqual(search_position(board, depth).move.to_algebraic(), "h8h7")

    def test_mate_in_one_is_played(self):
        for depth in range(1, 5):
            with self.subTest(depth=depth):
                board = Board("6k1/8/6K1/8/8/8/8/R7 w - - 0 1")
                result = search_position(board, depth)
                self.assertEqual(result.move.to_algebraic(), "a1a8")
                self.assertEqual(result.score, MATE - 1)

    def test_faster_mate_preferred(self):
        # Mate in 1 is available alongside slower mates; depth 3 sees both.
        board = Board("k7/8/1K6/8/8/8/8/7R w - - 0 1")
        self.assertEqual(mate_in(board, 2), 1)
        result = search_position(board, 3)
        self.assertEqual(result.move.to_algebraic(), "h1h8")
        self.assertEqual(result.score, MATE - 1)


class AlwaysMoveTest(unittest.TestCase):
    POSITIONS = [
        Board.STARTING_FEN,
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "7k/5K2/8/8/8/8/8/R7 b - - 0 1",
        "k7/8/2K5/8/8/8/8/7R b - - 0 1",
        "8/8/8/8/8/8/8/K6k w - - 0 1",
    ]

    def test_returns_legal_move(self):
        for fen in self.POSITIONS:
            for depth in (1, 2, 3):
                with self.subTest(fen=fen, depth=depth):
                    board = Board(fen)
                    legal = {m.to_algebraic() for m in get_legal_moves(board)}
                    move = search_position(board, depth).move
                    self.assertIn(move.to_algebraic(), legal)
                    self.assertEqual(board.to_fen(), fen)  # board restored

    def test_no_move_when_game_over(self):
        mated = Board("R5k1/8/6K1/8/8/8/8/8 b - - 0 1")
        self.assertIsNone(search_position(mated, 2).move)

    def test_invalid_depth_rejected(self):
        for depth in (0, -1, 2.5, "3"):
            with self.subTest(depth=depth):
                with self.assertRaises(ValueError):
                    search_position(Board(), depth)

    def test_find_best_move_prints_mate_distance(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            move = search.find_best_move(Board("k7/8/2K5/8/8/8/8/7R w - - 0 1"), 3)
        self.assertIsNotNone(move)
        self.assertIn("Mate in 2", out.getvalue())


if __name__ == "__main__":
    unittest.main()
