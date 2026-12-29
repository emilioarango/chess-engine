"""UCI front end: scripted command sessions against uci.py as a subprocess,
plus unit tests of its helpers."""

import os
import queue
import subprocess
import sys
import threading
import time
import unittest

from helpers import ROOT, Board, get_legal_moves
import uci

PROTOCOL_PREFIXES = ("id ", "option ", "uciok", "readyok", "info ", "bestmove ")


class UciProcess:
    def __init__(self):
        self.proc = subprocess.Popen([sys.executable, "-B", os.path.join(ROOT, "uci.py")],
                                     cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1)
        self.lines = queue.Queue()
        self.all_lines = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.put(line.rstrip("\n"))

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def expect(self, prefix, timeout=10.0):
        """Read lines until one starts with prefix; return (line, lines read)."""
        deadline = time.monotonic() + timeout
        seen = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError("no %r within %.1fs; got %r" % (prefix, timeout, seen))
            try:
                line = self.lines.get(timeout=remaining)
            except queue.Empty:
                continue
            seen.append(line)
            self.all_lines.append(line)
            if line.startswith(prefix):
                return line, seen

    def close(self):
        try:
            self.send("quit")
            self.proc.wait(timeout=10)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.stderr.close()
        return self.proc.returncode


def legal_ucis(fen, moves=()):
    board = Board(fen)
    for u in moves:
        board.make_move({m.to_algebraic(): m for m in get_legal_moves(board)}[u])
    return {m.to_algebraic() for m in get_legal_moves(board)}


class UciSessionTest(unittest.TestCase):
    def setUp(self):
        self.e = UciProcess()

    def tearDown(self):
        self.assertEqual(self.e.close(), 0)
        for line in self.e.all_lines:          # stdout carries protocol only
            self.assertTrue(line.startswith(PROTOCOL_PREFIXES), line)

    def best(self, timeout=10.0):
        line, seen = self.e.expect("bestmove", timeout)
        return line.split()[1], seen

    def test_handshake(self):
        self.e.send("uci")
        _, seen = self.e.expect("uciok")
        self.assertTrue(any(l.startswith("id name") for l in seen))
        self.assertTrue(any(l.startswith("option name Hash") for l in seen))
        self.e.send("isready")
        self.e.expect("readyok")

    def test_go_depth_reports_each_iteration(self):
        self.e.send("position startpos")
        self.e.send("go depth 3")
        move, seen = self.best()
        depths = [int(l.split()[2]) for l in seen if l.startswith("info depth")]
        self.assertEqual(depths, [1, 2, 3])
        self.assertIn(move, legal_ucis(Board.STARTING_FEN))

    def test_go_nodes_stops_and_reports_hashfull(self):
        self.e.send("position startpos")
        self.e.send("go nodes 200")
        move, seen = self.best()
        self.assertIn(move, legal_ucis(Board.STARTING_FEN))
        info = [l for l in seen if l.startswith("info depth")]
        self.assertTrue(info)
        self.assertTrue(any(" seldepth " in l and " hashfull " in l for l in info))

    def test_position_with_moves(self):
        moves = ["e2e4", "e7e5", "g1f3", "b8c6"]
        self.e.send("position startpos moves " + " ".join(moves))
        self.e.send("go depth 2")
        move, _ = self.best()
        self.assertIn(move, legal_ucis(Board.STARTING_FEN, moves))

    def test_mate_scores_from_side_to_move(self):
        self.e.send("position fen 6k1/8/6K1/8/8/8/8/R7 w - - 0 1")
        self.e.send("go depth 3")
        move, seen = self.best()
        self.assertEqual(move, "a1a8")
        self.assertIn("score mate 1", seen[-2])
        # Black to move and mated next move: negative mate score.
        self.e.send("position fen 7k/5K2/8/8/8/8/8/R7 b - - 0 1")
        self.e.send("go depth 3")
        move, seen = self.best()
        self.assertEqual(move, "h8h7")
        self.assertIn("score mate -1", seen[-2])

    def test_movetime(self):
        self.e.send("position startpos")
        t0 = time.monotonic()
        self.e.send("go movetime 300")
        move, _ = self.best()
        elapsed = time.monotonic() - t0
        self.assertIn(move, legal_ucis(Board.STARTING_FEN))
        self.assertLess(elapsed, 0.3 + 0.5)

    def test_infinite_then_stop_and_isready_during_search(self):
        self.e.send("position startpos")
        self.e.send("go infinite")
        time.sleep(0.3)
        self.e.send("isready")
        self.e.expect("readyok", timeout=1.0)     # answered while searching
        t0 = time.monotonic()
        self.e.send("stop")
        move, _ = self.best(timeout=2.0)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn(move, legal_ucis(Board.STARTING_FEN))

    def test_clock_time_management(self):
        self.e.send("position startpos")
        t0 = time.monotonic()
        self.e.send("go wtime 3000 btime 3000 winc 0 binc 0")
        move, _ = self.best()
        # ~3000/30 = 100 ms budget; generous bound for slow machines.
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn(move, legal_ucis(Board.STARTING_FEN))

    def test_repetition_history_from_position_moves(self):
        # Black is a queen down but can force threefold repetition, but only
        # because of the moves already played (from test_rules).
        start = "n6k/8/8/8/8/8/8/3Q3K b - - 0 1"
        moves = "a8b6 h1g1 b6a8 g1h1 a8b6 h1g1 b6a8 g1h2 a8c7 h2g1"
        self.e.send("position fen %s moves %s" % (start, moves))
        self.e.send("go depth 2")
        move, seen = self.best()
        self.assertEqual(move, "c7a8")
        self.assertIn("score cp 0", seen[-2])

    def test_illegal_input_reported_engine_survives(self):
        self.e.send("position startpos moves e2e5")
        self.e.expect("info string error")
        self.e.send("position fen not a fen")
        self.e.expect("info string error")
        self.e.send("frobnicate")
        self.e.expect("info string unknown command")
        self.e.send("isready")
        self.e.expect("readyok")

    def test_new_game_and_hash_option(self):
        self.e.send("setoption name Hash value 1")
        self.e.send("ucinewgame")
        self.e.send("position startpos moves d2d4")
        self.e.send("go depth 2")
        move, _ = self.best()
        self.assertIn(move, legal_ucis(Board.STARTING_FEN, ["d2d4"]))

    def test_checkmated_position_reports_null_move(self):
        self.e.send("position fen R5k1/8/6K1/8/8/8/8/8 b - - 0 1")
        self.e.send("go depth 2")
        move, _ = self.best()
        self.assertEqual(move, "0000")


class UciHelpersTest(unittest.TestCase):
    def test_uci_score(self):
        from search import MATE
        self.assertEqual(uci.uci_score(35, 'w'), "cp 35")
        self.assertEqual(uci.uci_score(35, 'b'), "cp -35")
        self.assertEqual(uci.uci_score(MATE - 3, 'w'), "mate 2")
        self.assertEqual(uci.uci_score(MATE - 3, 'b'), "mate -2")
        self.assertEqual(uci.uci_score(-(MATE - 2), 'w'), "mate -1")

    def test_allocate_time(self):
        self.assertIsNone(uci.allocate_time('w'))
        self.assertAlmostEqual(uci.allocate_time('w', wtime=30000, btime=1), 1.0)
        self.assertAlmostEqual(uci.allocate_time('b', wtime=1, btime=30000, binc=1000), 1.8)
        # Never more than half the remaining time, never below the floor.
        self.assertLessEqual(uci.allocate_time('w', wtime=1000, winc=5000), 0.5)
        self.assertGreaterEqual(uci.allocate_time('w', wtime=1), uci.MIN_MOVE_MS / 1000)

    def test_parse_go(self):
        self.assertEqual(uci.parse_go("depth 4 movetime 500".split()),
                         {"depth": 4, "movetime": 500})
        self.assertEqual(uci.parse_go("wtime 100 btime 200 winc 1 binc 2 movestogo 7".split()),
                         {"wtime": 100, "btime": 200, "winc": 1, "binc": 2, "movestogo": 7})
        self.assertEqual(uci.parse_go(["infinite", "ponder"]), {"infinite": True})
        self.assertEqual(uci.parse_go("nodes 500".split()), {"nodes": 500})


if __name__ == "__main__":
    unittest.main()
