"""Evaluation properties that must hold whatever the weights are."""

import unittest

from helpers import Board, get_legal_moves
from evaluate import evaluate


def mirror_fen(fen: str) -> str:
    """The same position with colours swapped: board flipped top to bottom,
    piece colours exchanged, side to move, castling and en passant mirrored."""
    placement, turn, castling, ep, *counters = fen.split()
    flipped = "/".join(rank.swapcase() for rank in reversed(placement.split("/")))
    turn = "b" if turn == "w" else "w"
    if castling != "-":
        castling = "".join(sorted(castling.swapcase(), key="KQkq".index))
    if ep != "-":
        ep = ep[0] + {"3": "6", "6": "3"}[ep[1]]
    return " ".join([flipped, turn, castling, ep, *counters])


POSITIONS = [
    Board.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "7k/8/8/8/3K4/8/P7/8 w - - 0 1",
    "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",
]


class SymmetryTest(unittest.TestCase):
    def test_mirror_helper(self):
        fen = "r3k2r/8/8/3pP3/8/8/8/R3K2R w Kq d6 0 1"
        self.assertEqual(mirror_fen(fen), "r3k2r/8/8/8/3Pp3/8/8/R3K2R b Qk d3 0 1")
        self.assertEqual(mirror_fen(mirror_fen(fen)), fen)

    def test_colour_flip_negates_score(self):
        """Swapping colours must exactly negate the White-perspective score,
        in every position of several small trees."""
        checked = [0]

        def visit(board, depth):
            fen = board.to_fen()
            self.assertEqual(evaluate(Board(mirror_fen(fen))), -evaluate(board), fen)
            checked[0] += 1
            if depth:
                for move in get_legal_moves(board):
                    board.make_move(move)
                    visit(board, depth - 1)
                    board.undo_move()

        for fen in POSITIONS:
            visit(Board(fen), 2)
        self.assertGreater(checked[0], 4000)

    def test_start_position_is_balanced(self):
        # White to move, so the retained tempo bonus is included.
        from evaluate import TEMPO
        self.assertEqual(evaluate(Board()), TEMPO)



class TaperedEvalTest(unittest.TestCase):
    def test_endgame_king_prefers_centre(self):
        # Finding 3 of the review: v1 scored a central king in a pawn
        # endgame 60 cp worse than a cornered one.
        central = evaluate(Board("7k/8/8/8/3K4/8/P7/8 w - - 0 1"))
        corner = evaluate(Board("7k/8/8/8/8/8/P7/7K w - - 0 1"))
        self.assertGreater(central, corner)

    def test_middlegame_king_prefers_shelter(self):
        castled = evaluate(Board("r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 w - - 0 1"))
        central = evaluate(Board("r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2NK1N2/PPPP1PPP/R1BQ3R w - - 0 1"))
        self.assertGreater(castled, central)

    def test_blend_endpoints_and_symmetry(self):
        from evaluate import _blend, MAX_PHASE
        self.assertEqual(_blend(100, -40, MAX_PHASE), 100)   # pure middlegame
        self.assertEqual(_blend(100, -40, 0), -40)           # pure endgame
        for mg, eg, ph in ((7, 3, 5), (101, -13, 11), (-55, 9, 23)):
            self.assertEqual(_blend(-mg, -eg, ph), -_blend(mg, eg, ph))



class PawnStructureTest(unittest.TestCase):
    def pawns(self, white, black):
        from evaluate import _pawn_structure
        sq = lambda n: ("87654321".index(n[1]), "abcdefgh".index(n[0]))
        return _pawn_structure([sq(n) for n in white], [sq(n) for n in black])

    def test_passed_pawn_bonus_grows_with_rank(self):
        scores = [self.pawns([f"d{r}"], [])[1] for r in range(2, 8)]
        self.assertEqual(scores, sorted(scores))
        self.assertGreater(scores[-1], scores[0])

    def test_passed_pawn_detection(self):
        from evaluate import _is_passed
        sq = lambda n: ("87654321".index(n[1]), "abcdefgh".index(n[0]))
        d4 = sq("d4")
        self.assertTrue(_is_passed(*d4, True, []))
        self.assertFalse(_is_passed(*d4, True, [sq("d6")]))     # same file, ahead
        self.assertFalse(_is_passed(*d4, True, [sq("e6")]))     # adjacent file, ahead
        self.assertTrue(_is_passed(*d4, True, [sq("e3")]))      # behind: no longer relevant
        self.assertTrue(_is_passed(*d4, True, [sq("f5")]))      # two files away
        d5 = sq("d5")                                           # Black pawn on d5
        self.assertFalse(_is_passed(*d5, False, [sq("c3")]))
        self.assertTrue(_is_passed(*d5, False, [sq("c6")]))

    def test_doubled_and_isolated_penalised(self):
        healthy = self.pawns(["c2", "d2", "e2"], ["c7", "d7", "e7"])
        doubled = self.pawns(["c2", "d2", "d3"], ["c7", "d7", "e7"])
        isolated = self.pawns(["a2", "d2", "e2"], ["c7", "d7", "e7"])
        self.assertLess(doubled[0], healthy[0])
        self.assertLess(isolated[0], healthy[0])

    def test_cache_matches_direct_computation(self):
        import evaluate as ev
        ev._pawn_cache.clear()

        def visit(board, depth):
            w = [(r, c) for r in range(8) for c in range(8) if board.squares[r][c] == "P"]
            b = [(r, c) for r in range(8) for c in range(8) if board.squares[r][c] == "p"]
            self.assertEqual(ev._pawn_structure_cached(w, b), ev._pawn_structure(w, b))
            if depth:
                for move in get_legal_moves(board):
                    board.make_move(move)
                    visit(board, depth - 1)
                    board.undo_move()

        for fen in POSITIONS:
            visit(Board(fen), 2)
        self.assertLessEqual(len(ev._pawn_cache), ev.PAWN_CACHE_MAX)

    def test_symmetric_pawn_structure_is_zero(self):
        self.assertEqual(self.pawns(["a2", "c3", "c4", "h5"], ["a7", "c6", "c5", "h4"]), (0, 0))



class PieceTermsTest(unittest.TestCase):
    def assertBlended(self, actual, mg, eg, phase):
        """A term's effect on the final score equals its blended value, to
        within 1 cp: the score blends the *total* and rounds once, so a
        single term's share can differ from blending it alone by rounding."""
        from evaluate import MAX_PHASE
        exact = (mg * phase + eg * (MAX_PHASE - phase)) / MAX_PHASE
        self.assertLessEqual(abs(actual - exact), 1, (actual, exact))

    def term_contribution(self, fen, *names):
        """Score with the given weights minus score with them set to zero."""
        import evaluate as ev
        saved = {n: getattr(ev, n) for n in names}
        with_term = evaluate(Board(fen))
        try:
            for n in names:
                setattr(ev, n, 0)
            without = evaluate(Board(fen))
        finally:
            for n, v in saved.items():
                setattr(ev, n, v)
        return with_term - without

    def test_bishop_pair_bonus(self):
        from evaluate import BISHOP_PAIR_MG, BISHOP_PAIR_EG, _blend
        names = ("BISHOP_PAIR_MG", "BISHOP_PAIR_EG")
        # White has the pair; phase = 2 (two bishops).
        self.assertBlended(self.term_contribution("4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1", *names),
                           BISHOP_PAIR_MG, BISHOP_PAIR_EG, 2)
        # Bishop + knight: no pair, no bonus.
        self.assertEqual(self.term_contribution("4k3/8/8/8/8/8/8/2B1KN2 w - - 0 1", *names), 0)
        # Both sides have the pair: cancels.
        self.assertEqual(self.term_contribution("2b1kb2/8/8/8/8/8/8/2B1KB2 w - - 0 1", *names), 0)

    def test_rook_files(self):
        from evaluate import (ROOK_OPEN_FILE_MG, ROOK_OPEN_FILE_EG, ROOK_SEMI_OPEN_FILE_MG,
                              ROOK_SEMI_OPEN_FILE_EG, _blend)
        names = ("ROOK_OPEN_FILE_MG", "ROOK_OPEN_FILE_EG",
                 "ROOK_SEMI_OPEN_FILE_MG", "ROOK_SEMI_OPEN_FILE_EG")
        phase = 2                                            # one rook
        # d-file: no pawns -> open.
        self.assertBlended(self.term_contribution("4k3/pp6/8/8/8/8/PP6/3RK3 w - - 0 1", *names),
                           ROOK_OPEN_FILE_MG, ROOK_OPEN_FILE_EG, phase)
        # b-file: only a Black pawn -> semi-open.
        self.assertBlended(self.term_contribution("4k3/pp6/8/8/8/8/P7/1R2K3 w - - 0 1", *names),
                           ROOK_SEMI_OPEN_FILE_MG, ROOK_SEMI_OPEN_FILE_EG, phase)
        # a-file: own pawn -> nothing.
        self.assertEqual(self.term_contribution("4k3/pp6/8/8/8/8/PP6/R3K3 w - - 0 1", *names), 0)


    def test_mobility_counts(self):
        from evaluate import _mobility, MOBILITY
        sq = lambda n: ("87654321".index(n[1]), "abcdefgh".index(n[0]))
        empty = [["."] * 8 for _ in range(8)]
        # Knight on d4 on an empty board: 8 squares. Corner knight: 2.
        r, c = sq("d4")
        per_mg, per_eg, typical = MOBILITY['N']
        self.assertEqual(_mobility(empty, [("N", r, c)]),
                         (per_mg * (8 - typical), per_eg * (8 - typical)))
        r, c = sq("a1")
        self.assertEqual(_mobility(empty, [("N", r, c)])[0], per_mg * (2 - typical))
        # Rook on a1 hemmed in by own pieces on a2 and b1: 0 squares.
        # With an enemy pawn on a2 instead it can capture: 1 square.
        board = [["."] * 8 for _ in range(8)]
        board[6][0], board[7][1] = "P", "N"
        per_mg, _, typical = MOBILITY['R']
        self.assertEqual(_mobility(board, [("R", 7, 0)])[0], per_mg * (0 - typical))
        board[6][0] = "p"
        self.assertEqual(_mobility(board, [("R", 7, 0)])[0], per_mg * (1 - typical))
        # Black pieces count negatively: a black rook on a8 hemmed in by its
        # own a7 pawn and b8 knight mirrors the white case exactly.
        mirrored = [["."] * 8 for _ in range(8)]
        mirrored[1][0], mirrored[0][1] = "p", "n"
        board[6][0] = "P"
        self.assertEqual(_mobility(mirrored, [("r", 0, 0)]),
                         tuple(-x for x in _mobility(board, [("R", 7, 0)])))


    def test_king_safety(self):
        from evaluate import _king_safety
        def ks(fen):
            b = Board(fen)
            return _king_safety(b.squares, b.king_sq)
        # Same Black setup; White's castled king with an intact shield beats
        # one whose shield pawns have advanced, which beats an open g-file.
        intact = ks("6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1")
        advanced = ks("6k1/5ppp/8/8/8/5PPP/8/6K1 w - - 0 1")
        open_g = ks("6k1/5ppp/8/8/8/8/5P1P/6K1 w - - 0 1")
        self.assertEqual(intact, 0)                       # symmetric
        self.assertGreater(intact, advanced)
        self.assertGreater(advanced, open_g)
        # Middlegame only: with no pieces left (phase 0) the score is pure
        # endgame, so king safety must not change it.
        # (The feature is switched on here, as it is off by default.)
        import evaluate as ev
        saved = (ev.KING_SHIELD_NEAR_MG, ev.KING_SHIELD_FAR_MG, ev.KING_OPEN_FILE_MG,
                 ev.USE_KING_SAFETY)
        fen = "6k1/5ppp/8/8/8/8/5P1P/6K1 w - - 0 1"
        try:
            ev.USE_KING_SAFETY = True
            with_ks = evaluate(Board(fen))
            ev.KING_SHIELD_NEAR_MG = ev.KING_SHIELD_FAR_MG = ev.KING_OPEN_FILE_MG = 0
            self.assertEqual(evaluate(Board(fen)), with_ks)
        finally:
            (ev.KING_SHIELD_NEAR_MG, ev.KING_SHIELD_FAR_MG, ev.KING_OPEN_FILE_MG,
             ev.USE_KING_SAFETY) = saved


    def test_feature_switches_remove_terms(self):
        """Switching a feature off equals switching it on with zero weights."""
        import evaluate as ev
        # Asymmetric on purpose (White's g-pawn is gone), so that king safety
        # and mobility do not cancel out between the two sides.
        fen = "r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2P1P/R1BQ1RK1 w - - 0 1"
        for switch, weights in (("USE_MOBILITY", ("MOBILITY",)),
                                ("USE_KING_SAFETY", ("KING_SHIELD_NEAR_MG", "KING_SHIELD_FAR_MG",
                                                     "KING_OPEN_FILE_MG"))):
            with self.subTest(switch=switch):
                original = getattr(ev, switch)
                saved = {w: getattr(ev, w) for w in weights}
                try:
                    setattr(ev, switch, False)
                    off = evaluate(Board(fen))
                    setattr(ev, switch, True)
                    on = evaluate(Board(fen))
                    for w in weights:
                        setattr(ev, w, {k: (0, 0, t) for k, (_, _, t) in saved[w].items()}
                                if w == "MOBILITY" else 0)
                    zeroed = evaluate(Board(fen))
                finally:
                    setattr(ev, switch, original)
                    for w, v in saved.items():
                        setattr(ev, w, v)
                self.assertEqual(off, zeroed)
                self.assertNotEqual(on, off)        # the feature does something

    def test_disabled_by_default(self):
        # Decided after the Phase 4 ablation matches (see CHANGELOG.md).
        import evaluate as ev
        self.assertFalse(ev.USE_MOBILITY)
        self.assertFalse(ev.USE_KING_SAFETY)
        self.assertTrue(ev.USE_TEMPO)

    def test_tempo_follows_the_side_to_move(self):
        import evaluate as ev
        fen_w = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
        fen_b = "4k3/8/8/8/8/8/8/4K3 b - - 0 1"
        saved = ev.USE_TEMPO
        try:
            ev.USE_TEMPO = True
            self.assertEqual(evaluate(Board(fen_w)), ev.TEMPO)
            self.assertEqual(evaluate(Board(fen_b)), -ev.TEMPO)
            self.assertEqual(evaluate(Board(mirror_fen(fen_w))), -evaluate(Board(fen_w)))
        finally:
            ev.USE_TEMPO = saved

if __name__ == "__main__":
    unittest.main()
