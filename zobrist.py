"""
zobrist.py — Zobrist hashing

A Zobrist hash gives every position a 64-bit number cheaply:

  • Give each (piece, square) pair, the side to move, each set of castling
    rights and each en-passant file a fixed random 64-bit number.
  • A position's hash is the XOR of the numbers for everything in it.

XOR undoes itself (x ^ k ^ k == x), so a move updates the hash by XOR-ing
out what changed and XOR-ing in the new state, a handful of operations
instead of rehashing 64 squares. Board.make_move does exactly that, and
compute_hash() below recomputes from scratch so tests can check the two
always agree.

Different positions can in principle share a hash. With 64 random bits the
chance for any given pair is about 1 in 1.8e19; a Python search visits a few
million positions at most, so a collision is very unlikely but possible.
Callers that need certainty (e.g. a transposition-table move) must still
check the move is legal before playing it.

The random numbers come from a fixed seed, so hashes are the same on every
run and every machine, which keeps searches reproducible.
"""

import random

_rng = random.Random(20261127)


def _rand64():
    return _rng.getrandbits(64)


PIECES = 'PNBRQKpnbrqk'

# PIECE_KEYS[piece][row][col]
PIECE_KEYS = {p: [[_rand64() for _ in range(8)] for _ in range(8)] for p in PIECES}

# XOR-ed in when Black is to move.
SIDE_KEY = _rand64()

# One number per combination of the four castling rights (bit mask below),
# so changing any rights is a single XOR out and XOR in.
CASTLE_BITS = {'wK': 1, 'wQ': 2, 'bK': 4, 'bQ': 8}
CASTLE_KEYS = [_rand64() for _ in range(16)]

# By file of the en-passant target, only when a capture there is possible
# (see Board.ep_square_for_key), matching the FIDE repetition rule.
EP_KEYS = [_rand64() for _ in range(8)]


def castle_index(castling: dict) -> int:
    index = 0
    for right, bit in CASTLE_BITS.items():
        if castling[right]:
            index |= bit
    return index


def compute_hash(board) -> int:
    """Hash of `board` computed from scratch (slow; used by load_fen and tests)."""
    h = 0
    for r in range(8):
        for c in range(8):
            p = board.squares[r][c]
            if p != '.':
                h ^= PIECE_KEYS[p][r][c]
    if board.turn == 'b':
        h ^= SIDE_KEY
    h ^= CASTLE_KEYS[castle_index(board.castling)]
    ep = board.ep_square_for_key()
    if ep is not None:
        h ^= EP_KEYS[ep[1]]
    return h
