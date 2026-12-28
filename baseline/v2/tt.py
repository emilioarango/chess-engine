"""
tt.py — Transposition table

Different move orders often reach the same position (1.Nf3 Nf6 2.Nc3 and
1.Nc3 Nf6 2.Nf3). The transposition table remembers what the search learned
about each position, keyed by its Zobrist hash, so a repeat visit can reuse
the result instead of searching the subtree again.

What is stored per position
  depth   how deep the stored result was searched; a result is only reused
          for a search of the same or smaller depth.
  score   the result, in the same White-perspective units as the search.
  flag    alpha-beta usually proves only a bound, not an exact value:
            EXACT  the true score (it fell inside the search window)
            LOWER  true score >= stored score (the search failed high)
            UPPER  true score <= stored score (the search failed low)
  move    best move found (as a (from, to, promotion) key), useful for
          move ordering even when the score cannot be reused.

Size limit: a fixed array of 2**bits slots. A position goes in slot
hash & mask; when two positions share a slot the newer search, or else the
deeper result, wins. Each filled slot holds a small tuple; about 2**18
slots is a few tens of MB in CPython.

Mate scores are relative to the root (MATE - ply), but the same position
can be reached at different plies. So they are stored relative to the
node ("mate in n from here") and converted back when loaded.
"""

from typing import NamedTuple, Optional

EXACT, LOWER, UPPER = 0, 1, 2

DEFAULT_BITS = 18


class Entry(NamedTuple):
    key: int            # full hash, to tell apart positions sharing a slot
    depth: int
    flag: int
    score: int
    move: Optional[tuple]
    generation: int


class TranspositionTable:
    def __init__(self, bits: int = DEFAULT_BITS):
        self.size = 1 << bits
        self.mask = self.size - 1
        self.slots = [None] * self.size
        self.generation = 0

    def clear(self):
        self.slots = [None] * self.size
        self.generation = 0

    def new_search(self):
        """Mark later stores as newer, so old entries get replaced first."""
        self.generation += 1

    def probe(self, key: int) -> Optional[Entry]:
        entry = self.slots[key & self.mask]
        if entry is not None and entry.key == key:
            return entry
        return None

    def store(self, key: int, depth: int, flag: int, score: int, move: Optional[tuple]):
        index = key & self.mask
        old = self.slots[index]
        if (old is None or old.key == key or old.generation != self.generation
                or depth >= old.depth):
            if move is None and old is not None and old.key == key:
                move = old.move                 # keep the best move we knew
            self.slots[index] = Entry(key, depth, flag, score, move, self.generation)

    def filled(self) -> int:
        return sum(1 for e in self.slots if e is not None)


def score_to_tt(score: int, ply: int, mate_threshold: int) -> int:
    """Root-relative mate score -> node-relative, for storing."""
    if score > mate_threshold:
        return score + ply
    if score < -mate_threshold:
        return score - ply
    return score


def score_from_tt(score: int, ply: int, mate_threshold: int) -> int:
    """Node-relative mate score -> root-relative, after loading."""
    if score > mate_threshold:
        return score - ply
    if score < -mate_threshold:
        return score + ply
    return score
