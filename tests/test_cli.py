"""Command-line validation for main.py (run as a subprocess)."""

import os
import subprocess
import sys
import unittest

from helpers import ROOT

MAIN = os.path.join(ROOT, "main.py")


def run(*args, stdin="quit\n", timeout=60):
    return subprocess.run([sys.executable, "-B", MAIN, *args], input=stdin,
                          capture_output=True, text=True, timeout=timeout, cwd=ROOT)


class CliValidationTest(unittest.TestCase):
    def test_bad_arguments_exit_2_with_message(self):
        cases = [
            (["--depth"], "expected one argument"),
            (["--depth", "x"], "must be a whole number"),
            (["--depth", "0"], "must be between 1 and 10"),
            (["--depth", "11"], "must be between 1 and 10"),
            (["--depth", "-3"], "must be between 1 and 10"),
            (["--fen", "garbage"], "invalid FEN"),
            (["--fen", "8/8/8/8/8/8/8/8 w - - 0 1"], "exactly one king"),
            (["--black", "--auto"], "cannot be combined"),
            (["--bogus"], "unrecognized arguments"),
        ]
        for args, fragment in cases:
            with self.subTest(args=args):
                proc = run(*args)
                self.assertEqual(proc.returncode, 2)
                self.assertIn(fragment, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)

    def test_existing_flags_still_work(self):
        for args in ([], ["--black"], ["--depth", "2"], ["--black", "--depth", "1"]):
            with self.subTest(args=args):
                proc = run(*args)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("Goodbye", proc.stdout)

    def test_in_game_commands(self):
        proc = run(stdin="fen\ne2e4\nundo\nresign\n", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("FEN: rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                      proc.stdout)
        self.assertIn("You resigned", proc.stdout)

    def test_auto_game_from_v1_bug_position_finishes(self):
        # v1 returned no move here and the game stopped silently.
        proc = run("--auto", "--depth", "3", "--fen", "7k/5K2/8/8/8/8/8/R7 b - - 0 1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("h8h7", proc.stdout)
        self.assertIn("Checkmate!  White wins!", proc.stdout)

    def test_auto_game_ends_in_draw_by_rule(self):
        proc = run("--auto", "--depth", "1", "--fen", "8/8/8/4k3/8/8/8/2B1K3 w - - 0 1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("neither side has enough material to mate", proc.stdout)


if __name__ == "__main__":
    unittest.main()
