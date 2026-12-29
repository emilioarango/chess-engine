"""Targeted search regressions: pruning, mates, promotions, draws, restore."""

import threading
import unittest

from helpers import Board, get_legal_moves, snapshot
from moves import is_in_check
from see import see
import search
from search import INF, MATE, search_position
from evaluate import evaluate


def play(board, *ucis):
    named = None
    for uci in ucis:
        named = {m.to_algebraic(): m for m in get_legal_moves(board)}
        board.make_move(named[uci])
    return board


class QuiescencePruningTest(unittest.TestCase):
    def test_delta_pruning_still_takes_a_free_queen(self):
        board = Board("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1")
        self.assertEqual(search_position(board, depth=1).move.to_algebraic(), "d1d5")

    def test_delta_pruning_can_skip_a_futile_pawn_grab(self):
        # Stand-pat is already far above alpha, so winning one pawn cannot
        # raise the score enough to matter. The node must still restore.
        fen = "4k3/8/8/3p4/8/8/8/3RK3 w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        stand = evaluate(board)
        previous = search.USE_DELTA
        search.USE_DELTA = True
        try:
            score = search._quiesce(board, stand + 2_000, stand + 2_100,
                                    maximising=True, ply=1)
        finally:
            search.USE_DELTA = previous
        self.assertEqual(score, stand)
        self.assertEqual(snapshot(board), before)

    def test_losing_capture_is_not_played(self):
        board = Board("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1")
        self.assertNotEqual(search_position(board, depth=1).move.to_algebraic(),
                            "d1d5")

    def test_checking_sacrifice_is_searched_in_quiescence(self):
        # Qxe5+ loses the queen to the e-pawn on a static count, but it is
        # a check, so quiescence must still search it.
        fen = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
        board = Board(fen)
        move = {m.to_algebraic(): m for m in get_legal_moves(board)}["h5e5"]
        self.assertLess(see(board, move), 0)
        board.make_move(move)
        self.assertTrue(is_in_check(board, "b"))
        after = board.to_fen()
        board.undo_move()

        seen = []
        original = search._quiesce

        def wrapped(node, alpha, beta, maximising, ply, count=True):
            seen.append(node.to_fen())
            return original(node, alpha, beta, maximising, ply, count)

        previous = search.USE_SEE_PRUNE
        search.USE_SEE_PRUNE = True
        search._quiesce = wrapped
        try:
            search._quiesce(Board(fen), -INF, INF, True, 0)
        finally:
            search._quiesce = original
            search.USE_SEE_PRUNE = previous
        self.assertIn(after, seen)

    def test_quiescence_finds_a_checking_capture_mate(self):
        fen = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
        score = search._quiesce(Board(fen), -INF, INF, True, 0)
        self.assertGreater(score, MATE - 100)


class MatePromotionDrawTest(unittest.TestCase):
    def test_forced_mate_in_one_is_played(self):
        board = Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
        result = search_position(board, depth=1)
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(result.score, MATE - 1)
        self.assertEqual(board.to_fen(),
                         "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")

    def test_promotion_avoids_stalemate(self):
        # f8=Q stalemates; the engine must promote to a rook (or otherwise
        # keep a mate) rather than throw the win away.
        fen = "8/5P1k/5K2/8/8/8/8/8 w - - 0 1"
        board = Board(fen)
        result = search_position(board, depth=3)
        self.assertNotEqual(result.move.to_algebraic(), "f7f8q")
        self.assertEqual(result.score, MATE - 3)
        self.assertEqual(board.to_fen(), fen)

    def test_quiet_underpromotion_is_available_to_quiescence(self):
        from moves import get_legal_captures
        board = Board("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
        promotions = {m.to_algebraic() for m in get_legal_captures(board)}
        self.assertIn("e7e8n", promotions)

    def test_repetition_history_is_honoured_and_board_restored(self):
        start = "n6k/8/8/8/8/8/8/3Q3K b - - 0 1"
        cycle = ("a8b6", "h1g1", "b6a8", "g1h1")
        to_root = ("a8b6", "h1g1", "b6a8", "g1h2", "a8c7", "h2g1")
        board = play(Board(start), *cycle, *to_root)
        fen = board.to_fen()
        before = snapshot(board)
        result = search_position(board, 2)
        self.assertEqual(result.move.to_algebraic(), "c7a8")
        self.assertEqual(result.score, 0)
        self.assertEqual(board.to_fen(), fen)
        self.assertEqual(snapshot(board), before)

    def test_lmr_still_finds_mate_and_restores_the_board(self):
        fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_LMR
        search.USE_LMR = True
        try:
            result = search_position(board, depth=3)
        finally:
            search.USE_LMR = previous
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(result.score, MATE - 1)
        self.assertEqual(snapshot(board), before)

    def test_lmr_still_finds_rook_mate_in_three(self):
        fen = "1k6/8/8/2K5/8/8/8/7R w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_LMR
        search.USE_LMR = True
        try:
            result = search_position(board, depth=5)
        finally:
            search.USE_LMR = previous
        self.assertIn(result.move.to_algebraic(), {"c5b6", "c5c6"})
        self.assertEqual(result.score, MATE - 5)
        self.assertEqual(snapshot(board), before)

    def test_lmr_timeout_restores_the_board(self):
        fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_LMR
        search.USE_LMR = True
        try:
            result = search_position(board, movetime=0.03)
        finally:
            search.USE_LMR = previous
        legal = {m.to_algebraic() for m in get_legal_moves(board)}
        self.assertIn(result.move.to_algebraic(), legal)
        self.assertEqual(snapshot(board), before)

    def test_null_move_still_finds_mate_and_restores_the_board(self):
        fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_NULL
        search.USE_NULL = True
        try:
            result = search_position(board, depth=3)
        finally:
            search.USE_NULL = previous
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(result.score, MATE - 1)
        self.assertEqual(snapshot(board), before)

    def test_null_move_timeout_restores_the_board(self):
        fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_NULL
        search.USE_NULL = True
        try:
            result = search_position(board, movetime=0.03)
        finally:
            search.USE_NULL = previous
        legal = {m.to_algebraic() for m in get_legal_moves(board)}
        self.assertIn(result.move.to_algebraic(), legal)
        self.assertEqual(snapshot(board), before)

    def test_zugzwang_position_returns_a_legal_move(self):
        # White is not in check, but every move worsens the pawn ending.
        # Null-move pruning must refuse to pass here: White has only a pawn.
        fen = "8/8/8/8/1k6/8/1P6/1K6 w - - 0 1"
        board = Board(fen)
        legal = {m.to_algebraic() for m in get_legal_moves(board)}
        before = snapshot(board)
        self.assertFalse(search._has_non_pawn_material(board, "w"))
        previous = search.USE_NULL
        search.USE_NULL = True
        try:
            result = search_position(board, depth=4)
        finally:
            search.USE_NULL = previous
        self.assertIn(result.move.to_algebraic(), legal)
        self.assertEqual(snapshot(board), before)


class InterruptionRestoreTest(unittest.TestCase):
    POSITIONS = [
        Board.STARTING_FEN,
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    ]

    def test_timeout_and_stop_restore_every_search_path(self):
        for fen in self.POSITIONS:
            with self.subTest(fen=fen, kind="timeout"):
                board = Board(fen)
                before = snapshot(board)
                result = search_position(board, movetime=0.02)
                legal = {m.to_algebraic() for m in get_legal_moves(board)}
                self.assertIn(result.move.to_algebraic(), legal)
                self.assertEqual(snapshot(board), before)
            with self.subTest(fen=fen, kind="stop"):
                stop = threading.Event()
                stop.set()
                board = Board(fen)
                before = snapshot(board)
                result = search_position(board, depth=20, stop=stop)
                legal = {m.to_algebraic() for m in get_legal_moves(board)}
                self.assertIn(result.move.to_algebraic(), legal)
                self.assertEqual(snapshot(board), before)

    def test_qsearch_and_see_leave_the_board_unchanged(self):
        fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        board = Board(fen)
        before = snapshot(board)
        search._quiesce(board, -INF, INF, True, 0)
        self.assertEqual(snapshot(board), before)
        for move in get_legal_moves(board):
            captured = board.squares[move.to_sq[0]][move.to_sq[1]] != "."
            if captured:
                see(board, move)
                self.assertEqual(snapshot(board), before)


if __name__ == "__main__":
    unittest.main()
