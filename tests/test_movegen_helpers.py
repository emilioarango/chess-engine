"""Fast move-generation helpers must agree exactly with the slow, obvious versions."""

import importlib.util
import os
import unittest

from helpers import ROOT, Board, get_legal_moves
from moves import get_legal_captures, has_legal_move, is_attacked, is_in_check, _pseudo_legal_moves


def _load_v1_is_attacked():
    """The original, obviously-correct moves module from baseline/v1.

    Loaded under a different module name so it cannot clash with v2's moves.
    Its functions only use Board features v2 still has (squares, turn,
    castling, en_passant, in_bounds, color, make/undo).
    """
    path = os.path.join(ROOT, "baseline", "v1", "moves.py")
    spec = importlib.util.spec_from_file_location("v1_moves_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_v1_moves = _load_v1_is_attacked()
v1_is_attacked = _v1_moves.is_attacked

POSITIONS = [
    Board.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",          # stalemate
    "R5k1/8/6K1/8/8/8/8/8 b - - 0 1",          # checkmate
]


def walk(board, depth, visit):
    """Call visit(board) on every position of the legal tree up to depth."""
    visit(board)
    if depth == 0:
        return
    for move in get_legal_moves(board):
        board.make_move(move)
        walk(board, depth - 1, visit)
        board.undo_move()


class HasLegalMoveTest(unittest.TestCase):
    def test_matches_full_generation(self):
        checked = [0]

        def visit(board):
            checked[0] += 1
            self.assertEqual(has_legal_move(board), bool(get_legal_moves(board)),
                             board.to_fen())

        for fen in POSITIONS:
            walk(Board(fen), 2, visit)
        self.assertEqual(checked[0], 4519)   # every node of every depth-2 tree visited

    def test_terminal_positions(self):
        self.assertFalse(has_legal_move(Board(POSITIONS[5])))
        self.assertFalse(has_legal_move(Board(POSITIONS[6])))
        self.assertTrue(is_in_check(Board(POSITIONS[6]), 'b'))


def _legal_noisy_from_full_generation(board):
    """Captures and promotions filtered from the full pseudo-legal list."""
    squares = board.squares
    ep = board.en_passant
    noisy = []
    for move in _pseudo_legal_moves(board):
        tr, tc = move.to_sq
        is_capture = squares[tr][tc] != '.' or (
            ep == (tr, tc) and squares[move.from_sq[0]][move.from_sq[1]] in 'Pp')
        if is_capture or move.promotion is not None:
            noisy.append(move)
    legal = []
    for move in noisy:
        board.make_move(move, record_key=False)
        if not is_in_check(board, board.opponent()):
            legal.append(move.to_algebraic())
        board.undo_move()
    return legal


class LegalCapturesTest(unittest.TestCase):
    def test_matches_filtered_full_generation(self):
        checked = [0]

        def visit(board):
            checked[0] += 1
            expected = _legal_noisy_from_full_generation(board)
            actual = [move.to_algebraic() for move in get_legal_captures(board)]
            self.assertEqual(actual, expected, board.to_fen())

        for fen in POSITIONS:
            walk(Board(fen), 2, visit)
        self.assertEqual(checked[0], 4519)



class IsAttackedTest(unittest.TestCase):
    def test_matches_v1_on_every_square(self):
        checked = [0]

        def visit(board):
            for r in range(8):
                for c in range(8):
                    for color in ("w", "b"):
                        checked[0] += 1
                        if is_attacked(board, (r, c), color) != v1_is_attacked(board, (r, c), color):
                            self.fail("is_attacked differs at %s%s by %s in %s"
                                      % ("abcdefgh"[c], "87654321"[r], color, board.to_fen()))

        for fen in POSITIONS:
            walk(Board(fen), 2, visit)
        self.assertEqual(checked[0], 4519 * 128)



class GenerationOrderTest(unittest.TestCase):
    def test_same_moves_in_same_order_as_v1(self):
        """Move ordering uses a stable sort, so generation order decides ties.
        v2's table-driven generator must produce v1's exact sequence."""
        def visit(board):
            ours = [m.to_algebraic() for m in get_legal_moves(board)]
            theirs = [m.to_algebraic() for m in _v1_moves.get_legal_moves(board)]
            self.assertEqual(ours, theirs, board.to_fen())

        for fen in POSITIONS:
            walk(Board(fen), 2, visit)


if __name__ == "__main__":
    unittest.main()
