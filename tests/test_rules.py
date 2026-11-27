"""Draw rules: dead positions, repetition, fifty-move rule, precedence."""

import unittest

from helpers import Board, get_legal_moves, mate_in
import search
from search import MATE, search_position
from rules import (game_result, is_insufficient_material, repetition_count)


def play(board, *ucis):
    for uci in ucis:
        legal = {m.to_algebraic(): m for m in get_legal_moves(board)}
        assert uci in legal, "%s illegal in %s" % (uci, board.to_fen())
        board.make_move(legal[uci])
    return board


class InsufficientMaterialTest(unittest.TestCase):
    DEAD = {
        "K v K": "8/8/8/4k3/8/8/8/4K3 w - - 0 1",
        "K+B v K": "8/8/8/4k3/8/8/8/2B1K3 w - - 0 1",
        "K v K+N": "8/8/8/4k3/8/8/8/1n2K3 w - - 0 1",
        "bishops one colour": "5b2/8/8/4k3/8/8/8/2B1K3 w - - 0 1",   # c1 and f8: both dark
        "three bishops one colour": "5b2/8/8/4k3/8/4B3/8/2B1K3 w - - 0 1",  # f8, e3, c1
    }
    ALIVE = {
        "K+N+N v K": "8/8/8/4k3/8/8/8/1NN1K3 w - - 0 1",
        "opposite bishops": "2b5/8/8/4k3/8/8/8/2B1K3 w - - 0 1",      # c1 dark, c8 light
        "K+N v K+B": "8/8/8/4k3/8/8/8/1Nb1K3 w - - 0 1",
        "K+P v K": "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1",
        "K+R v K": "8/8/8/4k3/8/8/8/R3K3 w - - 0 1",
        "startpos": Board.STARTING_FEN,
    }

    def test_dead(self):
        for name, fen in self.DEAD.items():
            with self.subTest(name):
                board = Board(fen)
                self.assertTrue(is_insufficient_material(board))
                self.assertEqual(game_result(board).reason, "insufficient material")

    def test_alive(self):
        for name, fen in self.ALIVE.items():
            with self.subTest(name):
                board = Board(fen)
                self.assertFalse(is_insufficient_material(board))
                self.assertIsNone(game_result(board))

    def test_search_scores_dead_children_as_draw(self):
        # Every White move keeps K+B v K, so every line is a dead draw.
        result = search_position(Board(self.DEAD["K+B v K"]), 2)
        self.assertEqual(result.score, 0)
        self.assertIsNotNone(result.move)


class PositionKeyTest(unittest.TestCase):
    def test_irrelevant_en_passant_square_ignored(self):
        after_e4 = play(Board(), "e2e4")
        self.assertEqual(after_e4.en_passant, (5, 4))        # e3 is stored...
        same_without_ep = Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
        self.assertEqual(after_e4.position_key(), same_without_ep.position_key())  # ...but not keyed

    def test_capturable_en_passant_square_counts(self):
        with_ep = Board("rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3")
        without = Board("rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3")
        self.assertNotEqual(with_ep.position_key(), without.position_key())

    def test_castling_rights_count(self):
        a = Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        b = Board("r3k2r/8/8/8/8/8/8/R3K2R w KQk - 0 1")
        self.assertNotEqual(a.position_key(), b.position_key())

    def test_side_to_move_counts(self):
        a = Board("8/8/8/4k3/8/8/8/R3K3 w - - 0 1")
        b = Board("8/8/8/4k3/8/8/8/R3K3 b - - 0 1")
        self.assertNotEqual(a.position_key(), b.position_key())


class RepetitionTest(unittest.TestCase):
    SHUFFLE = ("g1f3", "g8f6", "f3g1", "f6g8")

    def test_threefold_ends_game_twofold_does_not(self):
        board = play(Board(), *self.SHUFFLE)
        self.assertEqual(repetition_count(board), 2)
        self.assertIsNone(game_result(board))
        play(board, *self.SHUFFLE)
        self.assertEqual(repetition_count(board), 3)
        self.assertEqual(game_result(board).reason, "threefold repetition")

    def test_irreversible_move_resets_repetition(self):
        board = play(Board(), *self.SHUFFLE)
        play(board, "e2e4", "e7e5", *self.SHUFFLE)
        self.assertEqual(repetition_count(board), 2)   # only since e4/e5

    # Black is a queen down; knight a8/b6/c7 and white king h1/g1/h2 shuffle.
    START = "n6k/8/8/8/8/8/8/3Q3K b - - 0 1"
    CYCLE = ("a8b6", "h1g1", "b6a8", "g1h1")
    TO_ROOT = ("a8b6", "h1g1", "b6a8", "g1h2", "a8c7", "h2g1")  # root: Nc7, Kg1, Black

    def test_search_takes_threefold_with_history(self):
        # c7a8 recreates (Na8, Kg1, White to move) for the third time.
        board = play(Board(self.START), *self.CYCLE, *self.TO_ROOT)
        self.assertIsNone(game_result(board))
        result = search_position(board, 2)
        self.assertEqual(result.move.to_algebraic(), "c7a8")
        self.assertEqual(result.score, 0)

    def test_single_historical_repeat_is_not_a_draw(self):
        # Same root, but (Na8, Kg1) occurred only once before: c7a8 would be
        # just the second occurrence, so it must not be scored as a draw.
        board = play(Board(self.START), *self.TO_ROOT)
        result = search_position(board, 1)
        self.assertGreater(result.score, 300)          # White still clearly winning

    def test_repeat_inside_search_tree_is_a_draw(self):
        board = Board(self.START)
        search._root_index = 0
        play(board, *self.CYCLE)
        self.assertTrue(search._is_search_repetition(board))
        search._root_index = len(board.keys) - 1     # pretend the search started here
        self.assertFalse(search._is_search_repetition(board))


class FiftyMoveTest(unittest.TestCase):
    def test_every_move_reaches_fifty_moves(self):
        board = Board("7k/8/8/8/8/8/8/KQ6 w - - 99 80")
        self.assertIsNone(mate_in(board, 1))           # no mate available now
        result = search_position(board, 2)
        self.assertEqual(result.score, 0)

    def test_checkmate_beats_fifty_move_rule(self):
        board = Board("6k1/8/6K1/8/8/8/8/R7 w - - 99 80")
        result = search_position(board, 2)
        self.assertEqual(result.move.to_algebraic(), "a1a8")
        self.assertEqual(result.score, MATE - 1)
        play(board, "a1a8")
        self.assertEqual(board.halfmove_clock, 100)
        self.assertEqual(game_result(board), ("1-0", "checkmate"))

    def test_game_result_at_100(self):
        board = Board("7k/8/8/8/8/8/8/KQ6 b - - 100 80")
        self.assertEqual(game_result(board).reason, "fifty-move rule")
        self.assertIsNone(game_result(Board("7k/8/8/8/8/8/8/KQ6 b - - 99 80")))


class PrecedenceTest(unittest.TestCase):
    def test_stalemate_reported_before_fifty_moves(self):
        board = Board("7k/5Q2/6K1/8/8/8/8/8 b - - 100 80")
        self.assertEqual(game_result(board), ("1/2-1/2", "stalemate"))

    def test_checkmate_result(self):
        self.assertEqual(game_result(Board("R5k1/8/6K1/8/8/8/8/8 b - - 0 1")),
                         ("1-0", "checkmate"))
        self.assertEqual(game_result(Board("r5K1/8/6k1/8/8/8/8/8 w - - 0 1")),
                         ("0-1", "checkmate"))


if __name__ == "__main__":
    unittest.main()
