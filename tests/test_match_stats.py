"""Match statistics in tools/match.py."""

import os
import sys
import unittest

from helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import match  # noqa: E402


def game(white, black, result):
    wp = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[result]
    return {"points": {white: wp, black: 1 - wp}, "reason": "checkmate"}


class MatchStatsTest(unittest.TestCase):
    def test_counts_from_first_engine_view(self):
        results = [game("a", "b", "1-0"), game("b", "a", "1-0"),
                   game("a", "b", "1/2-1/2"), game("b", "a", "0-1")]
        s = match.summarise(results, "a")
        self.assertEqual((s["wins"], s["draws"], s["losses"], s["games"]), (2, 1, 1, 4))
        self.assertAlmostEqual(s["score"], 0.625)

    def test_interval_contains_score_and_is_defined_at_extremes(self):
        for score, n in ((0.0, 20), (0.5, 20), (0.75, 40), (1.0, 20)):
            lo, hi = match.score_interval(score, n)
            self.assertLessEqual(lo, score)
            self.assertGreaterEqual(hi, score)
            self.assertLess(hi - lo, 1.0)
        lo, _ = match.score_interval(1.0, 20)
        self.assertAlmostEqual(lo, 0.839, places=3)     # Wilson bound for 20/20

    def test_interval_narrows_with_more_games(self):
        w20 = match.score_interval(0.5, 20)
        w200 = match.score_interval(0.5, 200)
        self.assertLess(w200[1] - w200[0], w20[1] - w20[0])

    def test_elo_from_score(self):
        self.assertEqual(match.elo_from_score(0.5), 0)
        self.assertAlmostEqual(match.elo_from_score(0.75), 190.8, places=1)
        self.assertEqual(match.elo_from_score(1.0), float("inf"))


if __name__ == "__main__":
    unittest.main()
