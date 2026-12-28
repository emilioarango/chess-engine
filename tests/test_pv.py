"""Principal variation: legal line, starts with the best move, board restored."""

import unittest

from helpers import Board, get_legal_moves, snapshot
import search
from search import search_position


def play_pv(board, pv):
    played = []
    for move in pv:
        legal = {m.to_algebraic(): m for m in get_legal_moves(board)}
        uci = move.to_algebraic()
        if uci not in legal:
            raise AssertionError("illegal PV move %s in %s" % (uci, board.to_fen()))
        board.make_move(legal[uci])
        played.append(uci)
    return played


class PrincipalVariationTest(unittest.TestCase):
    def test_pv_starts_with_best_move_and_is_legal(self):
        fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        board = Board(fen)
        before = snapshot(board)
        result = search_position(board, depth=3)
        self.assertEqual(snapshot(board), before)
        self.assertTrue(result.pv)
        self.assertEqual(result.pv[0], result.move)
        probe = Board(fen)
        play_pv(probe, result.pv)
        self.assertGreaterEqual(len(result.pv), 1)

    def test_mate_in_one_pv_is_the_mating_move(self):
        board = Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
        result = search_position(board, depth=2)
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(result.pv[0].to_algebraic(), "d1d8")
        probe = Board(board.to_fen())
        play_pv(probe, result.pv)
        self.assertEqual(get_legal_moves(probe), [])

    def test_aspiration_still_finds_mate_and_restores_the_board(self):
        fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_ASPIRATION
        search.USE_ASPIRATION = True
        try:
            result = search_position(board, depth=3)
        finally:
            search.USE_ASPIRATION = previous
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(result.score, 99999)
        self.assertEqual(snapshot(board), before)

    def test_pvs_still_finds_mate_and_restores_the_board(self):
        fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
        board = Board(fen)
        before = snapshot(board)
        previous = search.USE_PVS
        search.USE_PVS = True
        try:
            result = search_position(board, depth=2)
        finally:
            search.USE_PVS = previous
        self.assertEqual(result.move.to_algebraic(), "d1d8")
        self.assertEqual(snapshot(board), before)

    def test_timeout_keeps_the_last_completed_pv(self):
        fen = Board.STARTING_FEN
        board = Board(fen)
        before = snapshot(board)
        result = search_position(board, movetime=0.05)
        self.assertEqual(snapshot(board), before)
        if result.depth >= 1:
            self.assertEqual(result.pv[0], result.move)
            play_pv(Board(fen), result.pv)


if __name__ == "__main__":
    unittest.main()
