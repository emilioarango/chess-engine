# Changelog

This log records engine changes, including experiments that were measured
and left disabled. Node counts are exact. Times and match results depend
on the machine.

v3 measurements were taken on a shared cloud VM (Intel Xeon, 4 cores,
Linux, Python 3.12.3) unless a record says otherwise. Earlier v2
measurements used an earlier VM and Python 3.11, 3.12, and 3.13. See the
README for the commands that reproduce the matches.

## v3 (merged)

Merged in [pull request #2](https://github.com/emilioarango/chess-engine/pull/2)
as commit `b8d05b7`. Frozen v1 and v2 remain unchanged.

### Phase 0: freeze and remeasure v2
- Froze the v2 engine (commit `500d5dc`) in `baseline/v2/`, guarded by
  SHA-256 hashes. v1 remains frozen and unchanged.
- Added GitHub Actions CI for the full unittest suite on Python 3.11,
  3.12 and 3.13. Tournaments stay out of CI.
- Extended `tools/match.py`: working-tree `v3`, frozen `v2`, external UCI
  binaries, opening files, seeds, target game counts, PGN export, and
  paired-opening (pentanomial) confidence intervals.
- Added `tools/report.py` for average completed depth, timed tactics,
  fallback frequency, overshoot, peak RSS and engine errors.
- Remeasured v2 on this VM (Python 3.12.3): 128 tests after the freeze
  (126 original + 2 new), tactics 17/17 at required depth, depth-4 bench
  182,065 nodes in 11.32 s (16,083 nps). Timed search worst overshoot
  3.9 ms. Timed tactics: 15/17 at 0.2 s, 17/17 at 1.0 s. At 0.1 s, 2 of 8
  bench positions fell back to depth 0. Peak RSS about 39 MB. These
  replace the older README timings for this machine; they are not an Elo
  rating. Full record: `bench/results/v2-baseline-py312.json`.

### Phase 1: quiescence correctness
- **Fixed:** quiescence now scores stalemate after a capture as a draw,
  and `get_legal_captures` includes quiet underpromotions.
- Added SEE, used only by optional ordering and pruning flags. A king
  recapture is ignored when the destination is still defended.
- Targeted regressions cover SEE, delta pruning, checking captures,
  forced mates, promotions, repetition history, zugzwang legality,
  search interruption, and board restoration.
- Retained configuration: correctness fixes on; SEE ordering, SEE
  pruning, and delta pruning off. 148 tests, tactics 17/17.
- Depth-4 bench of the retained engine: 283,507 nodes in 24.95 s
  (11,361 nps). The extra nodes come from searching more promotions and
  stalemate checks. Timed depth at 1.0 s averaged 3.50, against 4.13 for
  frozen v2. Timed tactics stayed 15/17 at 0.2 s and 17/17 at 1.0 s.
  Peak RSS about 36 MB. Record: `bench/results/v3-phase1-correctness-py312.json`.
- Correctness-only vs frozen v2, 60 games at 0.3 s, seed 1:
  +22 =15 −23, score 0.492, paired 95% CI 0.391–0.593. Kept because the
  change is a correctness fix and the match showed no meaningful
  regression. `matches/v3-qsearch-correctness-60g-0.3s.json`.

### Phase 1 experiments not retained
All matches below are v3 vs frozen v2 at 0.3 s per move, seed 1, on this
VM. Scores are from v3's point of view. None of these is an Elo rating.

| Experiment | Games | Result | Decision |
|---|---:|---|---|
| Early SEE + delta, before king-SEE and checking-capture fixes | 20 | +13 =5 −2, score 0.775 | Superseded; later code did not reproduce it |
| Same 20-game sample after those fixes | 20 | +8 =2 −10, score 0.450 | Not retained |
| SEE pruning + delta pruning | 60 | +20 =12 −28, score 0.433, paired CI 0.316–0.551 | Rejected |
| Correctness only | 20 | +7 =7 −6, score 0.525 | Screen only |
| SEE pruning only | 20 | +8 =2 −10, score 0.450 | Rejected |
| Delta pruning only | 20 | +5 =7 −8, score 0.425 | Rejected |
| SEE ordering only | 20 | +8 =6 −6, score 0.550 | Screen only |
| SEE ordering only | 60 | +24 =13 −23, score 0.508, paired CI 0.419–0.598 | Inconclusive; left off |

The early 20-game win is not a strength claim. After the SEE and
checking-capture fixes, neither pruning nor SEE ordering beat frozen v2
by a margin the matches can support. The rejected SEE+delta bench is
`bench/results/v3-phase1-qsearch-py312.json`: 75,591 nodes in 9.38 s,
but timed depth fell and the later matches did not confirm a gain.

### Phase 1: principal variation
- The search now records a principal variation. UCI `info` prints that
  line instead of only the best move.
- Behaviour is unchanged: on four depth-4 positions the best move, score
  and node count match the previous commit exactly. 151 tests, tactics
  17/17.

### Phase 1: principal variation search, not retained
- Added PVS: after the first move, later moves are searched with a null
  window and re-searched only if that window fails. On Kiwipete depth 4,
  nodes fell from 206,931 to 69,778 with the same move and score.
- 20-game screen vs the previous v3 commit, 0.3 s, seed 1:
  +5 =7 −8, score 0.425.
- 60-game validation vs the previous v3 commit: +22 =18 −20, score
  0.517, paired 95% CI 0.417–0.616. Inconclusive, so PVS stays off.
  Records: `matches/v3-pvs-vs-prev-20g-0.3s.json`,
  `matches/v3-pvs-vs-prev-60g-0.3s.json`.

### Phase 1: aspiration windows, not retained
- Added aspiration windows at the root. From depth 3, each iteration
  searches a 50-centipawn window around the previous score, doubles the
  window on a fail, and falls back to a full window. Mate scores use a
  full window. On Kiwipete depth 4, nodes fell from 206,931 to 125,245
  with the same move `e2a6` and score 81.
- 20-game screen vs the previous v3 commit, 0.3 s, seed 1:
  +5 =8 −7, score 0.450.
- 60-game validation vs the previous v3 commit: +24 =17 −19, score
  0.542, paired 95% CI 0.475–0.608. Inconclusive, so aspiration stays
  off. Records: `matches/v3-aspiration-vs-prev-20g-0.3s.json`,
  `matches/v3-aspiration-vs-prev-60g-0.3s.json`.

### Phase 2: late move reductions, not retained
- Added late move reductions. From depth 3, quiet moves after the first
  three are searched one ply shallower, then re-searched at full depth if
  they beat alpha. Captures, promotions, checks, evasions, the root, and
  positions with fewer than five non-king pieces stay at full depth. The
  sparse-ending guard was required: without it, fixed-depth rook mates
  were missed.
- On Kiwipete, depth 5 nodes fell from 1,061,098 to 297,888 and depth 6
  nodes from 1,931,799 to 1,255,923, with the same move `e2a6` and score
  44 in both cases.
- At 0.3 s the retained engine often finishes below the depth where LMR
  starts, so the longer clock was also measured. All matches below are
  vs the previous v3 commit, seed 1. Scores are not Elo ratings.
- 0.3 s, 20 games: +7 =8 −5, score 0.550.
- 0.3 s, 60 games: +21 =19 −20, score 0.508, paired 95% CI 0.432–0.584.
- 1.0 s, 20 games: +9 =3 −8, score 0.525.
- 1.0 s, 60 games: +29 =12 −19, score 0.583, paired 95% CI 0.475–0.692.
- 1.0 s, 200 games: +89 =41 −70, score 0.548, paired 95% CI 0.498–0.597.
  The interval still includes 0.5, so LMR stays off.
  Records: `matches/v3-lmr-vs-prev-20g-0.3s.json`,
  `matches/v3-lmr-vs-prev-60g-0.3s.json`,
  `matches/v3-lmr-vs-prev-20g-1.0s.json`,
  `matches/v3-lmr-vs-prev-60g-1.0s.json`,
  `matches/v3-lmr-vs-prev-200g-1.0s.json`.

### Match runner: parallel opening pairs
- `tools/match.py --workers N` plays independent opening pairs in separate
  processes. The seed still fixes the opening order before any game starts,
  and the JSON report is written back in pair order. `--workers 1` remains
  the default.

### Phase 2: faster movegen, same search
- `has_legal_move` now yields pseudo-legal moves one at a time and stops at
  the first legal move, instead of building the full list first. Quiescence
  asks this question at almost every leaf.
- `get_legal_captures` generates captures, en passant, and promotions
  directly, in the same order as filtering the full pseudo-legal list.
- `Move` uses `__slots__`, which cuts the cost of the millions of move
  objects a search allocates. Undo fields were already declared on the
  class.
- Depth-4 moves, scores, and node counts match the previous commit on
  startpos, Kiwipete, and position3: `b1c3 0 2239`, `e2a6 81 206931`,
  `b4f4 59 1846`. 161 tests, tactics 17/17.
- Depth-4 bench on this VM, best of 3: 283,507 nodes in 16.61 s
  (17,067 nps). The same bench immediately before these changes was
  25.34 s (11,190 nps) on one pass. Record:
  `bench/results/v3-speed-movegen-py312.json`. A castling-rights tuple
  and a cheaper evaluation scan were tried and dropped: the bench did
  not move beyond noise.
- 20-game screen vs the previous v3 commit, 0.3 s, seed 1, 4 workers:
  +11 =7 −2, score 0.725, paired 95% CI 0.554–0.896.
  `matches/v3-speed-vs-prev-20g-0.3s.json`.
- 60-game validation, same settings: +26 =15 −19, score 0.558, paired
  95% CI 0.457–0.660, 0 errors. The interval still includes 0.5, so this
  is not a confirmed playing-strength gain. The speedups stay because
  fixed-depth search is unchanged and the bench is clearly faster.
  `matches/v3-speed-vs-prev-60g-0.3s.json`.

### Phase 2: null-move pruning, not retained
- Added null-move pruning. A side that is not in check may pass, and if a
  reduced search of that pass still beats the window the node is cut off.
  The root, positions in check, consecutive passes, and sides with only
  king and pawns are excluded. The pass search keeps at least one ply and
  uses a null window. An early version searched the pass at depth 0 and
  roughly doubled Kiwipete nodes; that version was not matched.
- With the retained guards, Kiwipete depth 5 nodes fell from 1,061,098 to
  441,689 with the same move `e2a6` and score 44. Depth 4 nodes rose from
  206,931 to 211,970, with the same move and score. 159 tests, tactics
  17/17.
- Matches vs the previous v3 commit, seed 1:
  - 0.3 s, 20 games: +7 =9 −4, score 0.575.
  - 0.3 s, 60 games: +20 =17 −23, score 0.475, paired 95% CI 0.421–0.529.
  - 1.0 s, 20 games: +9 =1 −10, score 0.475.
- Both longer checks scored 0.475, so null-move pruning stays off. A
  60-game 1.0 s confirmation was stopped rather than run to completion.
  Records: `matches/v3-null-vs-prev-20g-0.3s.json`,
  `matches/v3-null-vs-prev-60g-0.3s.json`,
  `matches/v3-null-vs-prev-20g-1.0s.json`.

### Phase 3: evaluation
Kiwipete depth 4 on this VM, flags measured one at a time against the
retained engine. Eval cost is 20,000 calls on the Kiwipete position.
These times are not Elo ratings.

| Setting | Eval x20000 | Depth-4 nodes | Depth-4 time |
|---|---:|---:|---:|
| Mobility and king safety off | 0.249 s | 206,931 | 12.03 s |
| Mobility on | 0.417 s | 173,770 | 11.39 s |
| King safety on | 0.332 s | 193,974 | 12.45 s |
| Both on | 0.502 s | 171,351 | 12.30 s |

Mobility makes evaluation about two thirds slower. King safety adds about
a third. Neither term is free, and the earlier v2 ablations were already
negative.

- Mobility re-enabled vs the same engine with it off, 20 games, 0.3 s,
  seed 1, 4 workers: +8 =2 −10, score 0.450. Left off.
  `matches/v3-mobility-vs-off-20g-0.3s.json`.
- King safety re-enabled, same settings: +6 =5 −9, score 0.425. Left off.
  `matches/v3-kingsafety-vs-off-20g-0.3s.json`.
- Tempo: the side to move gets 10 centipawns. The bonus is equal in the
  middlegame and the endgame, and it flips with the side to move, so a
  colour-mirrored position still scores the opposite value. 20-game
  screen vs tempo off: +9 =9 −2, score 0.675, paired 95% CI 0.570–0.780.
  60-game validation: +27 =19 −14, score 0.608, paired 95% CI 0.515–0.701,
  0 errors. Tempo stays on. Records:
  `matches/v3-tempo-vs-off-20g-0.3s.json`,
  `matches/v3-tempo-vs-off-60g-0.3s.json`.
- With tempo on, the depth-4 bench is no longer node-identical to the
  previous commit, because the evaluation changed. One pass: 228,928
  nodes in 13.75 s. 162 tests, tactics 17/17.
- Texel tuning was skipped: no legal, documented position-and-result set
  was available, and training data was not invented.

### Phase 4: UCI reporting
- The engine identifies itself as `chess-engine v3`.
- `info` lines now include `seldepth` and `hashfull`.
- `go nodes N` stops after about N positions. The search still polls the
  limit every 32 nodes, so the count can overshoot slightly.
- Scripted UCI tests cover the new fields. The engine has still not been
  tried in a real GUI.

### Phase 5: final validation
All matches below used seed 1 and 4 workers on this VM. Scores are from
the first engine's point of view and are not Elo ratings.

- v3 vs frozen v2, 0.3 s, 20 games: +10 =6 −4, score 0.650, paired
  95% CI 0.468–0.832. `matches/v3-vs-v2-20g-0.3s.json`.
- v3 vs frozen v2, 0.3 s, 60 games: +34 =16 −10, score 0.700, paired
  95% CI 0.608–0.792, 0 errors, 0 fallbacks.
  `matches/v3-vs-v2-60g-0.3s.json`. The interval stays above 0.5.
- v3 vs frozen v2, 1.0 s, 20 games: +9 =2 −9, score 0.500, paired
  95% CI 0.237–0.763. Not extended. `matches/v3-vs-v2-20g-1.0s.json`.
- v3 vs frozen v1, 0.3 s, 20 games: +20 =0 −0.
  `matches/v3-vs-v1-20g-0.3s.json`.
- v3 vs frozen v1, 0.3 s, 60 games: +59 =0 −1, score 0.983, paired
  95% CI 0.951–1.000, 0 errors. v1's adapter played a fallback move 74
  times. `matches/v3-vs-v1-60g-0.3s.json`.
- Final report, Python 3.12.3: 163 tests, fixed-depth tactics 17/17,
  depth-4 bench 228,928 nodes in 13.44 s (17,039 nps). Timed depth
  averaged 2.75 at 0.3 s and 4.25 at 1.0 s. Fallbacks: 2/8 at 0.3 s and
  0/8 at 1.0 s. Worst overshoot 2.6 ms. Timed tactics 15/17 at 0.2 s and
  17/17 at 1.0 s. Peak RSS 39,572 kB. Engine errors 0.
  `bench/results/v3-final-py312.json`.

## v2 (merged)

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
