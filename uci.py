#!/usr/bin/env python3
"""
uci.py — Universal Chess Interface (UCI) front end

Lets chess GUIs (Arena, Cute Chess, BanksiaGUI, ...) and tools talk to the
engine. Run it as the engine command:

    python uci.py

Supported commands
  uci                      identify, list options, reply "uciok"
  isready                  reply "readyok" (also while searching)
  ucinewgame               clear the transposition table and other memory
  setoption name Hash value <MB>   resize the transposition table
  position startpos [moves m1 m2 ...]
  position fen <FEN> [moves m1 m2 ...]
  go [depth N] [movetime ms] [nodes N] [wtime ms] [btime ms] [winc ms] [binc ms]
     [movestogo N] [infinite]
  stop                     stop searching and reply with "bestmove"
  quit

Design
  • The search runs in a worker thread, so this loop keeps reading input:
    "stop" sets a threading.Event that the search polls every few dozen
    nodes, and "isready" is answered at once even mid-search.
  • stdout carries protocol lines only, written under a lock so lines from
    the two threads never interleave. Errors go to stderr or "info string".
  • "position ... moves ..." replays the moves on the board, so the game
    history is kept and repetitions are detected exactly as in a game.
  • Scores are reported from the side to move's point of view, as UCI
    requires (the search itself scores from White's point of view).
"""

import sys
import threading

from board import Board, FenError
from moves import get_legal_moves
import search
from search import MAX_DEPTH, is_mate_score, mate_in_moves
from tt import TranspositionTable

ENGINE_NAME = "chess-engine v3"
ENGINE_AUTHOR = "Emilio Arango"

DEFAULT_HASH_MB = 32
MAX_HASH_MB = 1024
BYTES_PER_ENTRY = 150          # rough CPython cost of one table slot + entry

# Time management for clock games ("go wtime ... btime ..."): spend about
# 1/MOVES_TO_GO of the remaining time plus most of the increment, never more
# than MAX_FRACTION of what is left, and keep a margin for process overhead.
MOVES_TO_GO = 30
INCREMENT_SHARE = 0.8
MAX_FRACTION = 0.5
SAFETY_MS = 50
MIN_MOVE_MS = 10

_out_lock = threading.Lock()


def send(line: str):
    with _out_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def uci_score(score: int, turn: str) -> str:
    """Search score (White's view) -> UCI 'cp N' or 'mate N', mover's view."""
    if turn == 'b':
        score = -score
    if is_mate_score(score):
        moves = mate_in_moves(score)
        return "mate %d" % (moves if score > 0 else -moves)
    return "cp %d" % score


def allocate_time(turn, wtime=None, btime=None, winc=0, binc=0, movestogo=None):
    """Seconds to spend on this move under a clock, or None if no clock."""
    left = wtime if turn == 'w' else btime
    if left is None:
        return None
    inc = winc if turn == 'w' else binc
    moves = movestogo if movestogo else MOVES_TO_GO
    budget = left / moves + inc * INCREMENT_SHARE
    budget = min(budget, left * MAX_FRACTION, left - SAFETY_MS)
    return max(budget, MIN_MOVE_MS) / 1000.0


def parse_position(tokens):
    """tokens after 'position' -> Board with the moves played."""
    if not tokens:
        raise ValueError("position needs 'startpos' or 'fen'")
    moves_at = tokens.index("moves") if "moves" in tokens else len(tokens)
    if tokens[0] == "startpos":
        board = Board()
    elif tokens[0] == "fen":
        board = Board(" ".join(tokens[1:moves_at]))
    else:
        raise ValueError("position needs 'startpos' or 'fen', got %r" % tokens[0])
    for uci in tokens[moves_at + 1:]:
        legal = {m.to_algebraic(): m for m in get_legal_moves(board)}
        move = legal.get(uci.lower())
        if move is None:
            raise ValueError("illegal move %r in position command" % uci)
        board.make_move(move)
    return board


def parse_go(tokens):
    """tokens after 'go' -> dict of limits."""
    limits = {}
    ints = {"depth", "movetime", "wtime", "btime", "winc", "binc", "movestogo", "nodes"}
    i = 0
    while i < len(tokens):
        name = tokens[i]
        if name in ints and i + 1 < len(tokens):
            limits[name] = int(tokens[i + 1])
            i += 2
        else:
            if name == "infinite":
                limits["infinite"] = True
            i += 1                      # ignore unsupported tokens (ponder, ...)
    return limits


class Engine:
    def __init__(self):
        self.board = Board()
        self.thread = None
        self.stop_event = threading.Event()
        self.infinite = False

    # ── search management ────────────────────────────────────────────────────

    def stop_search(self):
        if self.thread is not None:
            self.stop_event.set()
            self.thread.join()
            self.thread = None

    def go(self, limits):
        self.stop_search()
        depth = limits.get("depth")
        movetime = limits.get("movetime")
        movetime = movetime / 1000.0 if movetime else None
        clock = allocate_time(self.board.turn, limits.get("wtime"), limits.get("btime"),
                              limits.get("winc", 0), limits.get("binc", 0),
                              limits.get("movestogo"))
        if movetime is None:
            movetime = clock
        self.infinite = bool(limits.get("infinite"))
        if self.infinite:
            depth, movetime = MAX_DEPTH, None
        nodes_limit = limits.get("nodes")
        if depth is None and movetime is None and nodes_limit is None:
            depth = MAX_DEPTH if self.infinite else 6     # bare "go": modest default
        depth = min(depth, MAX_DEPTH) if depth is not None else None

        self.stop_event = threading.Event()
        board = self.board
        turn = board.turn

        def report(result):
            nps = int(result.nodes / result.time) if result.time > 0 else 0
            line = result.pv or ((result.move,) if result.move else ())
            pv = " pv %s" % " ".join(m.to_algebraic() for m in line) if line else ""
            hashfull = search.TT.filled() * 1000 // search.TT.size
            send("info depth %d seldepth %d score %s nodes %d nps %d hashfull %d time %d%s" % (
                result.depth, result.seldepth, uci_score(result.score, turn),
                result.nodes, nps, hashfull, int(result.time * 1000), pv))

        def run():
            try:
                result = search.search_position(board, depth=depth, movetime=movetime,
                                                stop=self.stop_event, on_iteration=report,
                                                nodes_limit=nodes_limit)
                move = result.move
            except Exception as e:                       # never die silently
                send("info string search error: %s" % e)
                legal = get_legal_moves(board)
                move = legal[0] if legal else None
            if self.infinite:
                # UCI: with "go infinite", bestmove only after "stop".
                self.stop_event.wait()
            send("bestmove %s" % (move.to_algebraic() if move else "0000"))

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    # ── command loop ─────────────────────────────────────────────────────────

    def handle(self, line: str) -> bool:
        """Process one command; returns False on quit."""
        tokens = line.split()
        if not tokens:
            return True
        cmd, args = tokens[0], tokens[1:]

        if cmd == "uci":
            send("id name %s" % ENGINE_NAME)
            send("id author %s" % ENGINE_AUTHOR)
            send("option name Hash type spin default %d min 1 max %d"
                 % (DEFAULT_HASH_MB, MAX_HASH_MB))
            send("uciok")
        elif cmd == "isready":
            send("readyok")
        elif cmd == "ucinewgame":
            self.stop_search()
            search.new_game()
            self.board = Board()
        elif cmd == "setoption":
            self.stop_search()
            self.set_option(args)
        elif cmd == "position":
            self.stop_search()
            try:
                self.board = parse_position(args)
            except (ValueError, FenError) as e:
                send("info string error: %s" % e)
        elif cmd == "go":
            try:
                self.go(parse_go(args))
            except ValueError as e:
                send("info string error: %s" % e)
        elif cmd == "stop":
            self.stop_search()
        elif cmd == "quit":
            self.stop_search()
            return False
        elif cmd in ("debug", "ponderhit", "register"):
            pass                                    # accepted, nothing to do
        else:
            send("info string unknown command: %s" % cmd)
        return True

    def set_option(self, args):
        # setoption name <id> [value <x>]
        if "name" not in args:
            return
        value_at = args.index("value") if "value" in args else len(args)
        name = " ".join(args[args.index("name") + 1:value_at]).lower()
        value = " ".join(args[value_at + 1:])
        if name == "hash":
            try:
                mb = max(1, min(int(value), MAX_HASH_MB))
            except ValueError:
                send("info string error: Hash must be a number of MB")
                return
            entries = mb * 1_000_000 // BYTES_PER_ENTRY
            search.TT = TranspositionTable(bits=max(entries.bit_length() - 1, 10))
        else:
            send("info string unknown option: %s" % name)


def main():
    engine = Engine()
    search.TT = TranspositionTable(
        bits=max((DEFAULT_HASH_MB * 1_000_000 // BYTES_PER_ENTRY).bit_length() - 1, 10))
    for line in sys.stdin:
        if not engine.handle(line.strip()):
            break
    engine.stop_search()


if __name__ == "__main__":
    main()
