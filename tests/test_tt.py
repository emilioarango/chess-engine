"""Transposition table: storage rules, mate-score adjustment, and the
safeguards that stop cached scores from creating false results."""

import unittest

from helpers import Board, get_legal_moves
import search
from search import MATE, MAX_PLY, search_position
from tt import (EXACT, LOWER, UPPER, TranspositionTable, score_from_tt, score_to_tt)

THRESHOLD = MATE - MAX_PLY


def play(board, *ucis):
    for uci in ucis:
        board.make_move({m.to_algebraic(): m for m in get_legal_moves(board)}[uci])
    return board


class TableTest(unittest.TestCase):
    def test_store_and_probe(self):
        tt = TranspositionTable(bits=4)
        tt.store(0xABC1, 3, EXACT, 42, ((6, 4), (4, 4), None))
        entry = tt.probe(0xABC1)
        self.assertEqual((entry.depth, entry.flag, entry.score), (3, EXACT, 42))
        self.assertIsNone(tt.probe(0xABC2))          # different position

    def test_size_is_fixed(self):
        tt = TranspositionTable(bits=4)
        for key in range(1000):
            tt.store(key, 1, EXACT, 0, None)
        self.assertEqual(len(tt.slots), 16)
        self.assertLessEqual(tt.filled(), 16)

    def test_slot_collision_does_not_return_wrong_position(self):
        tt = TranspositionTable(bits=4)
        tt.store(0x10, 5, EXACT, 7, None)            # same slot (low bits 0)
        self.assertIsNone(tt.probe(0x20))

    def test_replacement_prefers_depth_within_a_search(self):
        tt = TranspositionTable(bits=4)
        tt.store(0x10, 5, EXACT, 1, None)
        tt.store(0x20, 2, EXACT, 2, None)            # shallower, same slot: rejected
        self.assertIsNotNone(tt.probe(0x10))
        tt.new_search()
        tt.store(0x20, 2, EXACT, 2, None)            # entry from an older search: replaced
        self.assertIsNotNone(tt.probe(0x20))

    def test_keeps_known_move_when_storing_without_one(self):
        tt = TranspositionTable(bits=4)
        move = ((6, 4), (4, 4), None)
        tt.store(0x10, 2, LOWER, 5, move)
        tt.store(0x10, 3, UPPER, 1, None)
        self.assertEqual(tt.probe(0x10).move, move)

    def test_mate_scores_are_node_relative(self):
        # Mate found 5 plies from the root, stored at a node 3 plies deep:
        # "mate in 2 plies from here". Loaded at ply 7 it must mean mate at 9.
        stored = score_to_tt(MATE - 5, 3, THRESHOLD)
        self.assertEqual(score_from_tt(stored, 7, THRESHOLD), MATE - 9)
        stored = score_to_tt(-(MATE - 5), 3, THRESHOLD)
        self.assertEqual(score_from_tt(stored, 7, THRESHOLD), -(MATE - 9))
        self.assertEqual(score_from_tt(score_to_tt(123, 4, THRESHOLD), 9, THRESHOLD), 123)


class SearchWithTableTest(unittest.TestCase):
    def setUp(self):
        search.new_game()

    def test_mate_distance_survives_reuse(self):
        board = Board("k7/8/2K5/8/8/8/8/7R w - - 0 1")           # mate in 2
        first = search_position(board, depth=4)
        second = search_position(board, depth=4)                 # table now full
        self.assertEqual(first.score, MATE - 3)
        self.assertEqual(second.score, MATE - 3)

    def test_table_reduces_work(self):
        fen = "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        cold = search_position(Board(fen), depth=3).nodes
        warm = search_position(Board(fen), depth=3).nodes
        self.assertLess(warm, cold)

    def test_fifty_move_rule_not_hidden_by_cached_scores(self):
        # Queen up, but no capture or pawn move is possible: with the clock
        # at 96, every line reaches 100 half-moves within 4 plies before any
        # mate, so the correct depth-5 score is a draw. A search with the
        # clock at 0 fills the table with "White wins" scores for the same
        # positions; those must not leak into the second search.
        search_position(Board("7k/8/8/8/8/8/8/KQ6 w - - 0 80"), depth=5)
        near_fifty = search_position(Board("7k/8/8/8/8/8/8/KQ6 w - - 96 80"), depth=5)
        self.assertEqual(near_fifty.score, 0)

    def test_root_is_never_cut_by_cached_score(self):
        # From RepetitionTest: at this root Black can force a threefold
        # repetition only because of the game history. First search the same
        # position without that history (storing a losing score for it),
        # then with history: the repetition draw must still be found.
        start = "n6k/8/8/8/8/8/8/3Q3K b - - 0 1"
        cycle = ("a8b6", "h1g1", "b6a8", "g1h1")
        to_root = ("a8b6", "h1g1", "b6a8", "g1h2", "a8c7", "h2g1")
        no_history = play(Board(start), *to_root)
        self.assertGreater(search_position(no_history, depth=2).score, 300)
        with_history = play(Board(start), *cycle, *to_root)
        self.assertEqual(with_history.hash, no_history.hash)     # same position
        result = search_position(with_history, depth=2)
        self.assertEqual(result.move.to_algebraic(), "c7a8")
        self.assertEqual(result.score, 0)


if __name__ == "__main__":
    unittest.main()
