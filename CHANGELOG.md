# Changelog

All measurements were taken on one shared cloud VM (Intel Xeon @ 2.30 GHz,
4 cores, Linux, Python 3.11/3.12/3.13) and vary by machine. Node counts are
exact; times and match results are not. Matches are v2 versions against
each other or against the frozen original (`baseline/v1`), with each
opening played from both colours at equal time per move. See the README
for the commands that reproduce them.

This log includes changes that failed, made the engine weaker or showed
no measurable benefit.

## v2 (unreleased)

### Phase 0: baseline
- Froze the original engine (commit `45d087f`) in `baseline/v1/`, guarded by
  SHA-256 hashes in a test.
- Added `unittest` perft tests (5 reference positions), make/undo
  round-trip tests, and `bench.py` (fixed positions, time, nodes, NPS,
  machine info).
- Added a behaviour-neutral node counter: same moves, scores and node
  counts as v1 on all benchmark positions.

### Phase 1: correctness and cleanup
- **Fixed:** mates were scored with `float('inf')`, so `inf - depth == inf`.
  Fast and slow mates looked the same, and when every move lost to mate
  the search returned `None` and the game stopped silently. Mates now
  score `MATE - ply`, and a legal move is always returned.
- **Added:** threefold repetition, the fifty-move rule and dead positions
  (K v K, K+B v K, K+N v K, bishops all on one colour), in both the game
  and the search. Checkmate beats the fifty-move rule.
- **Added:** FEN validation with specific errors. Missing move counters
  default to `0 1`. `Board("")` is now an error; it used to load the start
  position.
- **Added:** CLI validation (`argparse`; `--depth` 1–10; new `--fen`).
- Added `.gitignore` and an MIT licence, removed the committed `__pycache__`,
  and deleted the dead `_cr_squares` dict.
- **Cost:** repetition keys made search about 13% slower (Phase 3's Zobrist
  hashing later replaced them).

### Phase 2: performance (behaviour unchanged, verified by identical moves and nodes)
| Change | Depth-4 bench |
|---|---|
| Legal moves generated once per node; leaves only test for any legal move | 18.54 → 5.14 s |
| King squares tracked instead of scanned | 5.14 → 4.89 s |
| No repetition keys for legality probes | 4.89 → 4.45 s |
| Precomputed attack tables | 4.45 → 3.29 s |
| Table-driven move generation (order preserved) | 3.29 → 2.70 s |

### Phase 3: search
- Iterative deepening with `--movetime` and a stop flag. Worst measured
  overshoot: 2.7 ms.
- Quiescence search (captures, queen promotions, all evasions in check, no
  stand pat in check). Fixes v1's horizon blunder (`Qxd5?? cxd5` at
  depth 1). **Fixed-depth search became about 4× slower** because each leaf
  now resolves exchanges. Strength is judged by matches instead.
- Zobrist hashing, updated incrementally. **Costs about 16%** in
  move-making; recovered by the transposition table.
- Transposition table with depth, bound flags and node-relative mate
  scores. Safeguards: path-dependent draws are checked before probing, the
  root is never cut off, and there is no probe or store within reach of
  the fifty-move rule.
- Move ordering: transposition-table move, captures (MVV-LVA), promotions,
  killers, history heuristic.
- `make_move` now resets the en-passant and castling flags on the `Move`
  object, so a move object can be replayed safely.
- Preliminary match vs v1, 20 games at 0.3 s: **+20 =0 −0**.

### Phase 4: evaluation (each step matched 20 games vs the previous one at 0.2 s)
| Change | Result vs previous | Kept |
|---|---|---|
| Tapered mg/eg evaluation + endgame king table (fixes the cornered-king endgame) | +11 =5 −4 | yes |
| Passed, doubled and isolated pawns | +10 =6 −4 | yes |
| Pawn-structure cache (speed only) | 11.17 → 9.94 s | yes |
| Bishop pair | +7 =5 −8 (inconclusive) | yes |
| Rooks on open and semi-open files | +6 =7 −7 (inconclusive) | yes |
| Mobility | +7 =5 −8; **ablation, 60 games:** 0.458 vs without | **off by default** |
| King safety (pawn shield, open files) | +6 =4 −10; **ablation, 60 games:** 0.483 vs without | **off by default** |
| All of Phase 4 vs end of Phase 3 | **+13 =3 −4** (Elo +168, 95% CI +4 to +333) | — |

- Mobility and king safety showed no measurable benefit and together cost
  about 20% of search speed. Both are switched off
  (`evaluate.USE_MOBILITY`, `evaluate.USE_KING_SAFETY`), but the code and
  tests remain for re-testing after tuning.
- The match runner's normal-approximation confidence interval printed
  `+inf` at 100% and was replaced with a Wilson interval.

### Phase 5: UCI
- `uci.py`: `uci`, `isready`, `ucinewgame`, `setoption Hash`, `position`,
  `go` (depth, movetime, clock, increment, movestogo, infinite), `stop`,
  `quit`. The search runs in a worker thread, and stdout carries protocol
  only.
- 60-game stress match through the real `uci.py`: 6,157 plies, 0 errors.
  End-to-end `go movetime` overshoot was 1–7 ms after the handshake.
- **Not yet tested in a real GUI.**

### Phase 6: proof and documentation
- Tactical suite of 17 positions with solutions from independent
  brute-force solvers. v2 and v1 both solve all 17 at the minimum depth,
  so it is a correctness check, not a strength measure.
- **Final match, v2 vs v1, 60 games at 0.3 s: +59 =1 −0** (score 0.992,
  Elo 95% CI +437 to +1224). v1 averaged 0.27 s per move against v2's
  0.31 s (it cannot be interrupted, so its adapter stops early).
- Final depth-4 bench: 9.34–9.55 s on Python 3.11–3.13, about 19,000
  positions per second. Worst time-limit overshoot: 3.1 ms.
- **Known weakness found:** in very tactical positions depth 1 alone takes
  200–250 ms (quiescence explosion), so at very short time limits the
  engine falls back to its capture-ordered first move.
