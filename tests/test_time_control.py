"""Iterative deepening and time limits.

Wall-clock assertions use a generous tolerance because test machines can
be slow or busy; tools/overshoot.py measures the actual overshoot.
"""

import threading
import time
import unittest

from helpers import Board, get_legal_moves, snapshot
from search import search_position

TOLERANCE = 0.25        # seconds; measured overshoot is reported separately

POSITIONS = [
    Board.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
]


def legal_ucis(board):
    return {m.to_algebraic() for m in get_legal_moves(board)}


class TimeLimitTest(unittest.TestCase):
    def test_returns_legal_move_within_limit_and_restores_board(self):
        for fen in POSITIONS:
            for movetime in (0.05, 0.3):
                with self.subTest(fen=fen, movetime=movetime):
                    board = Board(fen)
                    before = snapshot(board)
                    t0 = time.perf_counter()
                    result = search_position(board, movetime=movetime)
                    elapsed = time.perf_counter() - t0
                    self.assertIn(result.move.to_algebraic(), legal_ucis(board))
                    self.assertEqual(snapshot(board), before)
                    self.assertLess(elapsed, movetime + TOLERANCE)

    def test_tiny_limit_still_returns_legal_move(self):
        board = Board(POSITIONS[1])
        before = snapshot(board)
        result = search_position(board, movetime=1e-6)
        self.assertIn(result.move.to_algebraic(), legal_ucis(board))
        self.assertEqual(snapshot(board), before)

    def test_stop_flag(self):
        stop = threading.Event()
        stop.set()
        board = Board(POSITIONS[0])
        result = search_position(board, depth=30, stop=stop)
        self.assertIn(result.move.to_algebraic(), legal_ucis(board))
        self.assertLess(result.time, TOLERANCE)

    def test_stop_from_another_thread(self):
        stop = threading.Event()
        timer = threading.Timer(0.2, stop.set)
        board = Board(POSITIONS[2])
        before = snapshot(board)
        timer.start()
        result = search_position(board, depth=30, stop=stop)
        timer.cancel()
        self.assertGreaterEqual(result.depth, 1)
        self.assertLess(result.time, 0.2 + TOLERANCE)
        self.assertEqual(snapshot(board), before)

    def test_depth_caps_timed_search(self):
        result = search_position(Board(POSITIONS[0]), depth=2, movetime=60)
        self.assertEqual(result.depth, 2)

    def test_reports_each_completed_iteration(self):
        seen = []
        search_position(Board(POSITIONS[0]), depth=3, on_iteration=seen.append)
        self.assertEqual([r.depth for r in seen], [1, 2, 3])
        self.assertTrue(all(r.move is not None for r in seen))

    def test_invalid_limits(self):
        for kwargs in ({}, {"movetime": 0}, {"movetime": -1}, {"depth": 0},
                       {"nodes_limit": 0},
                       {"depth": 2, "movetime": float("nan")}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    search_position(Board(), **kwargs)


if __name__ == "__main__":
    unittest.main()
