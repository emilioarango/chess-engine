"""Zobrist hashing: incremental updates must equal full recalculation."""

import unittest

from helpers import Board, get_legal_moves
from zobrist import compute_hash

POSITIONS = [
    Board.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",   # castling
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",                                # en passant
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",         # promotions
    "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3",            # live ep square
]


def play(board, *ucis):
    for uci in ucis:
        board.make_move({m.to_algebraic(): m for m in get_legal_moves(board)}[uci])
    return board


class ZobristTest(unittest.TestCase):
    def test_incremental_equals_full_through_make_and_undo(self):
        checked = [0]

        def walk(board, depth):
            for move in get_legal_moves(board):
                before = board.hash
                board.make_move(move)
                self.assertEqual(board.hash, compute_hash(board), move.to_algebraic())
                self.assertEqual(board.keys[-1], board.hash)
                checked[0] += 1
                if depth > 1:
                    walk(board, depth - 1)
                board.undo_move()
                self.assertEqual(board.hash, before)

        for fen in POSITIONS:
            with self.subTest(fen=fen):
                board = Board(fen)
                self.assertEqual(board.hash, compute_hash(board))
                walk(board, 3)
        self.assertGreater(checked[0], 100000)

    def test_hash_matches_position_identity(self):
        """Equal hashes exactly when position_key (the readable definition)
        is equal, over every position reached; this also shows no collision
        occurred in the sample."""
        by_key, by_hash = {}, {}

        def visit(board, depth):
            key = board.position_key()
            self.assertEqual(by_key.setdefault(key, board.hash), board.hash)
            self.assertEqual(by_hash.setdefault(board.hash, key), key)
            if depth:
                for move in get_legal_moves(board):
                    board.make_move(move)
                    visit(board, depth - 1)
                    board.undo_move()

        for fen in POSITIONS:
            visit(Board(fen), 3)
        self.assertGreater(len(by_key), 20000)

    def test_transposition_gives_same_hash(self):
        a = play(Board(), "g1f3", "g8f6", "b1c3")
        b = play(Board(), "b1c3", "g8f6", "g1f3")
        self.assertEqual(a.hash, b.hash)

    def test_side_castling_and_ep_change_hash(self):
        base = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
        self.assertNotEqual(Board(base).hash, Board(base.replace(" w ", " b ")).hash)
        self.assertNotEqual(Board(base).hash, Board(base.replace("KQkq", "Kkq")).hash)
        live = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"
        self.assertNotEqual(Board(live).hash, Board(live.replace(" f6 ", " - ")).hash)
        # After 1.e4 the e3 square cannot be captured on, so it is ignored.
        self.assertEqual(play(Board(), "e2e4").hash,
                         Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1").hash)

    def test_hash_is_reproducible(self):
        # Fixed seed: the start position always hashes the same way.
        self.assertEqual(Board().hash, compute_hash(Board()))
        self.assertEqual(Board().hash, Board().hash)


if __name__ == "__main__":
    unittest.main()
