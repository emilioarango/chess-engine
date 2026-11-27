"""FEN parsing: valid input round-trips, invalid input fails clearly."""

import os
import sys
import unittest

from helpers import ROOT, Board
from board import FenError
from test_perft import PERFT_CASES

sys.path.insert(0, ROOT)
import bench  # noqa: E402  (only for its fixed position list)

START = Board.STARTING_FEN

# (FEN, fragment the error message must contain)
BAD_FENS = [
    ("", "got 0"),
    ("garbage", "got 1"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq", "got 3"),
    (START + " extra", "got 7"),
    ("rnbqkbnr/pppppppp/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "8 ranks"),
    ("rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "invalid character '9'"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNRR w KQkq - 0 1", "rank 1 describes 9"),
    ("rnbqkbnr/ppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "rank 7 describes 7"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQXBNR w KQkq - 0 1", "invalid character 'X'"),
    ("8/8/8/8/8/8/8/8 w - - 0 1", "White must have exactly one king, found 0"),
    ("k7/8/8/8/8/8/8/KK6 w - - 0 1", "White must have exactly one king, found 2"),
    ("K7/8/8/8/8/8/8/8 w - - 0 1", "Black must have exactly one king, found 0"),
    ("k6P/8/8/8/8/8/8/K7 w - - 0 1", "pawns cannot stand on rank 8"),
    ("k7/8/8/8/8/8/8/K6p w - - 0 1", "pawns cannot stand on rank 1"),
    (START.replace(" w ", " x "), "side to move must be 'w' or 'b'"),
    (START.replace("KQkq", "KQkx"), "invalid castling character 'x'"),
    (START.replace("KQkq", "KKkq"), "appears twice"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBK1BNR w K - 0 1", "needs the king on e1"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN1 w K - 0 1", "needs a rook on h1"),
    ("rnbqkbn1/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w k - 0 1", "needs a rook on h8"),
    (START.replace(" - ", " e9 "), "must be like 'e3'"),
    (START.replace(" - ", " e3 "), "must be on rank 6"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e6 0 1",
     "no double-pushed pawn"),
    ("rnbqkbnr/pppp1ppp/4p3/4p3/8/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 1",
     "must be empty"),                                   # e6 itself is occupied
    ("rnbqkbnr/pppp1ppp/4n3/4p3/8/8/PPPPPPPP/RNBQKBNR w KQkq e6 0 1",
     "must be empty"),
    (START.replace(" 0 1", " -1 1"), "halfmove clock must be an integer >= 0"),
    (START.replace(" 0 1", " x 1"), "halfmove clock"),
    (START.replace(" 0 1", " 0 0"), "fullmove number must be an integer >= 1"),
    (START.replace(" 0 1", " 0 1.5"), "fullmove number"),
    ("R3k3/8/8/8/8/8/8/4K3 w - - 0 1", "Black is not to move but is in check"),
]


class FenValidationTest(unittest.TestCase):
    def test_bad_fens_rejected_with_clear_message(self):
        for fen, fragment in BAD_FENS:
            with self.subTest(fen=fen):
                with self.assertRaises(FenError) as ctx:
                    Board(fen)
                self.assertIn(fragment, str(ctx.exception))

    def test_fen_error_is_a_value_error(self):
        with self.assertRaises(ValueError):
            Board("garbage")

    def test_failed_load_leaves_board_unchanged(self):
        board = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        before = (board.to_fen(), list(board.keys), list(board.history))
        for fen, _ in BAD_FENS:
            with self.subTest(fen=fen):
                with self.assertRaises(FenError):
                    board.load_fen(fen)
                self.assertEqual((board.to_fen(), list(board.keys), list(board.history)),
                                 before)

    def test_missing_counters_default_to_0_1(self):
        self.assertEqual(Board("8/8/8/4k3/8/8/8/4K3 w - -").to_fen(),
                         "8/8/8/4k3/8/8/8/4K3 w - - 0 1")
        self.assertEqual(Board("8/8/8/4k3/8/8/8/4K3 b - - 12").to_fen(),
                         "8/8/8/4k3/8/8/8/4K3 b - - 12 1")

    def test_round_trip(self):
        fens = [f for _, f, _, _ in PERFT_CASES] + [f for _, f in bench.POSITIONS] + [
            "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3",
            "rnbqkbnr/pppp1ppp/8/8/3Pp3/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 3",
            "r3k2r/8/8/8/8/8/8/R3K2R b qK - 7 40",     # rights in unusual order
        ]
        for fen in fens:
            with self.subTest(fen=fen):
                expected = fen.replace("qK", "Kq")
                self.assertEqual(Board(fen).to_fen(), expected)

    def test_load_fen_resets_game_record(self):
        board = Board()
        from helpers import get_legal_moves
        board.make_move(get_legal_moves(board)[0])
        board.load_fen(START)
        self.assertEqual(board.history, [])
        self.assertEqual(len(board.keys), 1)


if __name__ == "__main__":
    unittest.main()
