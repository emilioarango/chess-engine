"""make_move followed by undo_move must restore the full board state.

Each special move type gets a targeted test that also checks the move did
what it should (so a no-op make would not pass), plus an exhaustive walk.
"""

import unittest

from helpers import Board, get_legal_moves, snapshot
from zobrist import compute_hash

KIWIPETE_W = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
KIWIPETE_B = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R b KQkq - 0 1"
EP_WHITE = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"
EP_BLACK = "rnbqkbnr/pppp1ppp/8/8/3Pp3/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 3"
PROMO_W = "r3k3/1P6/8/8/8/8/6p1/4K2R w Kq - 0 1"
PROMO_B = "r3k3/1P6/8/8/8/8/6p1/4K2R b Kq - 0 1"
POSITION4 = "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"


def sq(name):
    """'e1' -> (row, col) in the engine's layout (row 0 = rank 8)."""
    return ("87654321".index(name[1]), "abcdefgh".index(name[0]))


class NullPassTest(unittest.TestCase):
    def test_null_pass_restores_hash_and_en_passant(self):
        fen = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"
        board = Board(fen)
        before = snapshot(board)
        board.make_null()
        self.assertEqual(board.turn, "b")
        self.assertIsNone(board.en_passant)
        self.assertEqual(board.hash, compute_hash(board))
        board.undo_move()
        self.assertEqual(snapshot(board), before)


class MakeUndoTest(unittest.TestCase):
    def play(self, fen, uci):
        """Make the legal move `uci`, return (board, state_before, move)."""
        board = Board(fen)
        before = snapshot(board)
        legal = {m.to_algebraic(): m for m in get_legal_moves(board)}
        self.assertIn(uci, legal, "%s should be legal in %s" % (uci, fen))
        move = legal[uci]
        board.make_move(move)
        return board, before, move

    def assert_restores(self, board, before):
        board.undo_move()
        self.assertEqual(snapshot(board), before)

    def piece(self, board, name):
        r, c = sq(name)
        return board.squares[r][c]

    # ── Castling ─────────────────────────────────────────────────────────────

    def test_castling(self):
        cases = [
            (KIWIPETE_W, "e1g1", "g1", "K", "f1", "R", "h1", ("wK", "wQ")),
            (KIWIPETE_W, "e1c1", "c1", "K", "d1", "R", "a1", ("wK", "wQ")),
            (KIWIPETE_B, "e8g8", "g8", "k", "f8", "r", "h8", ("bK", "bQ")),
            (KIWIPETE_B, "e8c8", "c8", "k", "d8", "r", "a8", ("bK", "bQ")),
        ]
        for fen, uci, ksq, king, rsq, rook, rfrom, lost in cases:
            with self.subTest(move=uci):
                board, before, _ = self.play(fen, uci)
                self.assertEqual(self.piece(board, ksq), king)
                self.assertEqual(self.piece(board, rsq), rook)
                self.assertEqual(self.piece(board, rfrom), ".")
                for right in lost:
                    self.assertFalse(board.castling[right])
                self.assert_restores(board, before)

    # ── En passant ───────────────────────────────────────────────────────────

    def test_en_passant(self):
        cases = [
            (EP_WHITE, "e5f6", "f6", "P", "f5"),
            (EP_BLACK, "e4d3", "d3", "p", "d4"),
        ]
        for fen, uci, to, pawn, victim in cases:
            with self.subTest(move=uci):
                board, before, _ = self.play(fen, uci)
                self.assertEqual(self.piece(board, to), pawn)
                self.assertEqual(self.piece(board, victim), ".")
                self.assert_restores(board, before)

    def test_double_push_sets_en_passant_target(self):
        board, before, _ = self.play(Board.STARTING_FEN, "e2e4")
        self.assertEqual(board.en_passant, sq("e3"))
        self.assert_restores(board, before)

    # ── Promotion ────────────────────────────────────────────────────────────

    def test_promotions(self):
        for promo in "qrbn":
            cases = [
                (PROMO_W, "b7b8" + promo, "b8", promo.upper(), None),
                (PROMO_W, "b7a8" + promo, "a8", promo.upper(), "bQ"),  # captures a8 rook
                (PROMO_B, "g2g1" + promo, "g1", promo, None),
                (PROMO_B, "g2h1" + promo, "h1", promo, "wK"),          # captures h1 rook
            ]
            for fen, uci, to, expected, lost_right in cases:
                with self.subTest(move=uci):
                    board, before, _ = self.play(fen, uci)
                    self.assertEqual(self.piece(board, to), expected)
                    if lost_right:
                        self.assertFalse(board.castling[lost_right])
                    self.assert_restores(board, before)

    # ── Ordinary captures and clocks ─────────────────────────────────────────

    def test_captures(self):
        for uci in ("f3f6", "e5f7", "d5e6", "e2a6", "e5g6"):
            with self.subTest(move=uci):
                board, before, move = self.play(KIWIPETE_W, uci)
                self.assertNotEqual(move.captured, ".")
                self.assertEqual(board.halfmove_clock, 0)
                self.assert_restores(board, before)

    def test_quiet_move_clocks(self):
        # Black's quiet move increments the fullmove number and halfmove clock.
        board, before, _ = self.play(KIWIPETE_B, "a8b8")
        self.assertEqual(board.halfmove_clock, 1)
        self.assertEqual(board.fullmove_number, 2)
        self.assertFalse(board.castling["bQ"])  # rook left a8
        self.assert_restores(board, before)

    # ── Exhaustive walk ──────────────────────────────────────────────────────

    def test_exhaustive_walk(self):
        """Make/undo every legal move to depth 2 and compare state at every node."""

        def walk(board, depth):
            if depth == 0:
                return
            for move in get_legal_moves(board):
                before = snapshot(board)
                board.make_move(move)
                walk(board, depth - 1)
                board.undo_move()
                self.assertEqual(snapshot(board), before, move.to_algebraic())

        for fen in (KIWIPETE_W, KIWIPETE_B, POSITION4, EP_WHITE, PROMO_B):
            with self.subTest(fen=fen):
                walk(Board(fen), 2)



class UnrecordedProbeTest(unittest.TestCase):
    def test_probe_leaves_key_stack_alone(self):
        board = Board(KIWIPETE_W)
        recorded = get_legal_moves(board)[0]
        board.make_move(recorded)                     # recorded: adds a key
        keys = list(board.keys)
        self.assertEqual(len(keys), 2)
        for probe in get_legal_moves(board):
            before = snapshot(board)
            board.make_move(probe, record_key=False)
            self.assertEqual(board.keys, keys)        # no key added
            board.undo_move()
            self.assertEqual(snapshot(board), before)  # recorded key not popped
        board.undo_move()
        self.assertEqual(len(board.keys), 1)


def scan_kings(board):
    """King squares found the slow way, by looking at every square."""
    found = {}
    for r in range(8):
        for c in range(8):
            if board.squares[r][c] == 'K':
                found['w'] = (r, c)
            elif board.squares[r][c] == 'k':
                found['b'] = (r, c)
    return found


class KingTrackingTest(unittest.TestCase):
    def test_king_squares_after_fen_load(self):
        for fen in (Board.STARTING_FEN, KIWIPETE_W, POSITION4, PROMO_B):
            with self.subTest(fen=fen):
                board = Board(fen)
                self.assertEqual(board.king_sq, scan_kings(board))

    def test_king_squares_through_make_and_undo(self):
        """Tracked king squares match a full scan at every node, after
        every make and every undo, including castling (king moves two
        squares) and positions where kings capture."""
        checked = [0]

        def walk(board, depth):
            for move in get_legal_moves(board):
                board.make_move(move)
                self.assertEqual(board.king_sq, scan_kings(board), move.to_algebraic())
                checked[0] += 1
                if depth > 1:
                    walk(board, depth - 1)
                board.undo_move()
                self.assertEqual(board.king_sq, scan_kings(board), move.to_algebraic())

        for fen in (KIWIPETE_W, KIWIPETE_B, POSITION4, PROMO_W, PROMO_B,
                    "8/8/8/3k4/3P4/8/8/4K3 b - - 0 1"):      # king can capture a pawn
            with self.subTest(fen=fen):
                walk(Board(fen), 3)
        self.assertGreater(checked[0], 100000)

    def test_castling_moves_king_square(self):
        board, before, _ = MakeUndoTest().play(KIWIPETE_W, "e1g1")
        self.assertEqual(board.king_sq['w'], sq("g1"))
        board.undo_move()
        self.assertEqual(board.king_sq['w'], sq("e1"))


if __name__ == "__main__":
    unittest.main()
