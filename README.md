# Chess Engine

A complete chess engine in pure Python, written to be read and learned from.
It plays in the terminal or through the Universal Chess Interface (UCI).
The engine uses the standard library only and contains no code from other
engines.

The current release is **version 3**. It keeps the tested rules core, search,
and evaluation of version 2, then adds quiescence correctness fixes, a faster
move generator, a principal variation, richer UCI reporting, and a small
tempo bonus. Search ideas that failed to show a match gain remain in the
tree and stay off by default. Every strength figure below comes from
recorded matches that can be rerun.

[![tests](https://github.com/emilioarango/chess-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/emilioarango/chess-engine/actions/workflows/tests.yml)

---

## Requirements

Python **3.11 or newer**. Continuous integration runs the test suite on
Python 3.11, 3.12, and 3.13. There are no third-party dependencies.

Earlier versions claimed Python 3.7+. That claim was never verified, and
3.7–3.10 were not available to test.

## Quick start

```bash
git clone https://github.com/emilioarango/chess-engine.git
cd chess-engine
```

```bash
python3 main.py                       # play White against the engine (depth 3)
```

```bash
python3 main.py --black --movetime 2  # play Black; engine thinks up to 2 s per move
```

```bash
python3 main.py --auto --depth 4      # watch engine vs engine
```

```bash
python3 main.py --fen "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"   # start from a position
```

| Option | Meaning |
|---|---|
| `--black` | You play Black (default White) |
| `--auto` | Engine plays both sides (cannot be combined with `--black`) |
| `--depth N` | Search depth in plies, 1–10 (default 3). With `--movetime` it acts as a cap. |
| `--movetime S` | Time limit per engine move in seconds, e.g. `2` or `0.5` |
| `--fen "..."` | Start position. Missing move counters default to `0 1`. |

During a game, type a move in coordinate notation (`e2e4`, `e7e8q`) or a
command: `undo`, `resign`, `fen`, `quit`. Games end by checkmate,
stalemate, threefold repetition, the fifty-move rule, or insufficient
material. With nobody to claim them, repetition and fifty-move draws end
the game automatically.

The engine's score is always shown from **White's** point of view: "Mate in
2" next to a Black move means White mates.

## Using it in a chess GUI (UCI)

Add a new UCI engine in your GUI (Arena, Cute Chess, BanksiaGUI, and similar)
with the command:

```bash
python3 /path/to/chess-engine/uci.py
```

The engine identifies itself as `chess-engine v3`.

Supported commands: `uci`, `isready`, `ucinewgame`,
`setoption name Hash value <MB>`, `position startpos|fen ... [moves ...]`,
`go` with `depth`, `movetime`, `nodes`, `wtime`/`btime`/`winc`/`binc`/`movestogo`,
or `infinite`, `stop`, and `quit`.

Each completed iteration reports `info` with depth, seldepth, score, nodes,
nodes per second, hashfull, time, and the principal variation. The search
runs in a background thread, so `stop` and `isready` are answered while it
thinks. In clock games it spends about the remaining time ÷ 30 plus 80% of
the increment, and never more than half the remaining time. `go nodes N`
stops after about N positions; the search polls the limit every 32 nodes,
so the count can overshoot slightly. Hash size is approximate: the table
stores CPython objects, so a megabyte setting is a memory budget.

Pondering, MultiPV, and `searchmoves` are outside the current protocol
surface.

**Testing status:** covered by scripted command sessions (`tests/test_uci.py`).
A 60-game stress match through `uci.py` was recorded for v2 with 0 errors.
GUI testing of the v3 front end is still outstanding.

---

## Project structure

```
board.py      Board state, FEN parsing and validation, make/undo, king squares, Zobrist hash
zobrist.py    Zobrist hash keys (fixed seed) and full recalculation
moves.py      Attack tables, check detection, legal move generation
rules.py      Game-ending rules: mate, stalemate, repetition, fifty moves, dead positions
evaluate.py   Static evaluation; all weights in one WEIGHTS section
search.py     Iterative deepening alpha-beta, quiescence, ordering, time control
see.py        Static exchange evaluation, used by optional search flags
tt.py         Transposition table
main.py       Terminal game
uci.py        UCI front end
bench.py      Benchmark (fixed positions and depth)
tools/        match.py, engine_adapter.py, overshoot.py, tactics.py, report.py
tests/        unittest suite (perft, rules, search, evaluation, UCI, ...)
baseline/v1/  Frozen copy of the original engine, for comparison only
baseline/v2/  Frozen copy of the v2 engine, for comparison only
bench/results/, matches/   Recorded benchmark and match results
.github/workflows/tests.yml   CI: full unittest suite on Python 3.11–3.13
```

## How it works

### Board and moves

The board is an 8×8 list of characters: uppercase for White, lowercase for
Black, `.` for empty. `make_move` saves what `undo_move` needs and updates
the king squares and the Zobrist hash incrementally. Move generation produces
pseudo-legal moves from precomputed knight, king, and sliding-ray tables, then
keeps those that leave the king safe. `has_legal_move` stops at the first
legal move, which is the usual question at a search leaf. `get_legal_captures`
generates captures, en passant, and promotions directly, including quiet
underpromotions. The generator passes the standard perft counts. `Move` uses
`__slots__` to keep the cost of the many move objects a search allocates down.

### Rules

`rules.py` is shared by the game and the search, so they always agree. A
position's identity for repetition follows FIDE: same pieces, side to move,
castling rights, and *possible* en-passant captures.

### Search

- **Alpha-beta minimax** with scores from White's point of view.
- **Mate scores** are `MATE - ply`, so shorter mates are preferred and a
  legal move is always returned.
- **Iterative deepening** searches depth 1, 2, 3, ... and returns the best
  move of the last completed depth when time runs out. The completed
  principal variation is recorded with that move.
- **Quiescence search** continues through captures and promotions at the
  horizon, so exchanges are resolved before a leaf is scored. In check it
  searches every evasion. After a capture it scores stalemate as a draw.
- **Transposition table:** Zobrist-keyed and fixed-size, with depth, bound
  flag, and best move. Mate scores are stored relative to the node.
  Repetition and fifty-move draws are protected from stale cached scores.
- **Move ordering:** transposition-table move, captures (most valuable
  victim first), promotions, killer moves, history heuristic.
- **Static exchange evaluation** (`see.py`) is implemented for optional
  capture ordering and pruning. Those flags default off.

Optional search features that remain in the tree and default off:
principal variation search, aspiration windows, late move reductions,
null-move pruning, SEE ordering, SEE pruning, and delta pruning. Each was
measured; the matches are recorded in `CHANGELOG.md`.

### Evaluation

Each term has a middlegame and an endgame value, blended by the remaining
material (tapered evaluation):

- material and piece-square tables, with a separate endgame king table that
  centralises the king;
- passed, doubled, and isolated pawns (cached by pawn placement);
- bishop pair;
- rooks on open and semi-open files;
- a 10-centipawn tempo bonus for the side to move (`evaluate.USE_TEMPO`,
  on by default);
- mobility and king safety: implemented and **off by default**
  (`evaluate.USE_MOBILITY`, `evaluate.USE_KING_SAFETY`).

Mirroring the board and swapping colours exactly negates the score (tested).
All weights are hand-set.

---

## Tests

```bash
python3 -B -m unittest discover -s tests -v
```

The suite has **163 tests**. It covers:

- perft on five reference positions;
- make/undo of every special move;
- incremental vs full Zobrist hashing;
- mate distances against an independent brute-force solver;
- draw rules and their precedence;
- FEN and CLI validation;
- time limits and node limits;
- transposition-table safeguards;
- evaluation symmetry, including the tempo bonus;
- quiescence correctness, SEE, and the principal variation;
- UCI sessions, including `go nodes`, seldepth, and hashfull.

Tactical suite: 17 positions whose solutions come from independent
brute-force solvers.

```bash
python3 -B tools/tactics.py
```

The current engine solves all 17 at the minimum depth each needs. The suite
checks correctness. Timed tactics on the measurement VM were 15/17 at 0.2 s
and 17/17 at 1.0 s.

## Benchmarks

```bash
python3 -B bench.py --depth 4 --repeat 3            # current engine (v3)
python3 -B bench.py --engine v2 --depth 4           # frozen v2
python3 -B bench.py --engine v1 --depth 4           # frozen original
python3 -B tools/overshoot.py                       # time-limit overshoot
python3 -B tools/report.py --engine v3              # bench, tactics, depth, memory
```

Results for the current engine on the measurement VM (Intel Xeon, 4 cores,
Python 3.12.3; best of 3). Record: `bench/results/v3-final-py312.json`.

| Depth-4 bench (8 positions) | Nodes | Positions/s |
|---|---|---|
| v3 | 228,928 in 13.44 s | 17,039 |

Position counts include both full-width and quiescence positions. Timed
search on the same eight positions averaged depth 2.75 at 0.3 s and 4.25 at
1.0 s. Worst overshoot in that report was 2.6 ms. Peak RSS was about 39 MB.
At 0.05–0.30 s, 2 of 8 bench positions still fell back to the
capture-ordered first move. At 1.0 s there were no fallbacks.

v2's published depth-4 figures (about 19,000 nps on an earlier VM) used a
different node count and a different machine. Those figures remain
historical records.

## Strength: measured match results

```bash
python3 -B tools/match.py --engines v3 v2 --movetime 0.3 --games 60 --seed 1 --workers 4
python3 -B tools/match.py --engines v3 v1 --movetime 0.3 --games 60 --seed 1 --workers 4
```

`--workers N` plays independent opening pairs at once. The seed fixes the
opening order before any game starts. Each opening is played from both
colours at equal time per move and refereed by `rules.py`. The report gives
wins, draws, losses, errors, adjudications, and a paired-opening confidence
interval.

v3 results below were measured on the same VM as the bench above (Intel
Xeon, 4 cores, Python 3.12.3) and recorded in `matches/*.json`. Scores are
match scores. The paired interval treats each opening's two games as one
sample.

| Match | Games | Time/move | Result (first engine) | Score | Paired 95% CI |
|---|---|---|---|---|---|
| **v3 vs frozen v2** | 60 | 0.3 s | **+34 =16 −10** | **0.700** | **0.608–0.792** |
| v3 vs frozen v2 | 20 | 0.3 s | +10 =6 −4 | 0.650 | 0.468–0.832 |
| v3 vs frozen v2 | 20 | 1.0 s | +9 =2 −9 | 0.500 | 0.237–0.763 |
| **v3 vs frozen v1** | 60 | 0.3 s | **+59 =0 −1** | **0.983** | **0.951–1.000** |
| Tempo on vs off | 60 | 0.3 s | +27 =19 −14 | 0.608 | 0.515–0.701 |

The 0.3 s match against frozen v2 supports a gain: the paired interval
stays above 0.5. The 20-game screen at 1.0 s scored 0.500, so that longer
clock was left as a screen. Engine errors in the matches above: 0.

v1 has only a fixed-depth search that runs to completion, so its adapter
(`tools/engine_adapter.py`) deepens it from outside and starts a new depth
only if it should finish in time. Its known bug (returning no move when
every move loses to mate) is covered by playing its first legal move. In
the 60-game v3 vs v1 match that fallback ran 74 times. The frozen v1 files
are unchanged.

Historical v2 results on an earlier VM, kept for comparison:

| Match | Games | Time/move | Result (first engine) | Score (95% CI) | Elo diff. (95% CI) |
|---|---|---|---|---|---|
| **v2 (final) vs v1 (original)** | 60 | 0.3 s | **+59 =1 −0** | 0.992 (0.925–0.999) | **+830 (+437 to +1224)** |
| v2 end of Phase 3 vs v1 (preliminary) | 20 | 0.3 s | +20 =0 −0 | 1.000 (0.839–1.000) | ≥ +287 |
| v2 Phase 4 eval vs Phase 3 eval | 20 | 0.2 s | +13 =3 −4 | 0.725 (0.506–0.872) | +168 (+4 to +333) |
| Phase 4 with vs without mobility | 60 | 0.2 s | +24 =7 −29 | 0.458 (0.339–0.583) | −29 (−116 to +58) |
| Phase 4 with vs without king safety | 60 | 0.2 s | +23 =12 −25 | 0.483 (0.362–0.607) | −12 (−99 to +75) |

v3 re-screens of those two evaluation terms, 20 games at 0.3 s, scored
0.450 (mobility) and 0.425 (king safety). Both stay off.

To reproduce an ablation:

```bash
python3 -B tools/match.py --engines "v3|evaluate.USE_MOBILITY=True" v3 --movetime 0.3 --games 20 --seed 1
```

These are **relative** results between versions of this engine on one
machine. An absolute rating would need games against calibrated opponents,
which remain to be played.

## Known limits

- **Speed:** pure Python searches about 17,000 positions per second on the
  measurement VM, a few plies deep in typical middlegames.
- **Very short time limits in very tactical positions:** at 0.05–0.30 s,
  2 of 8 bench positions still fell back to the capture-ordered first move.
  At 1.0 s there were no fallbacks.
- **The transposition table** can still reuse a score that depended on a
  repetition deeper in the tree (graph-history interaction). The root and
  the fifty-move window are protected.
- **Weights are hand-set.** Texel tuning was skipped because no legal
  documented dataset was available.
- **UCI** currently covers the commands listed above. Pondering and MultiPV
  are unimplemented, GUI testing is still outstanding, and hash size is
  approximate.
- **Search options left off:** PVS, aspiration windows, late move
  reductions, null-move pruning, SEE ordering, SEE pruning, and delta
  pruning. Each is in the tree with the match that left it off recorded
  in `CHANGELOG.md`.

## Possible next steps

Pin-aware legal move generation, a cheaper evaluation scan, and Texel
tuning if a legal documented dataset becomes available.

## Resources

- [Chess Programming Wiki](https://www.chessprogramming.org/): perft
  numbers, search and evaluation techniques.
- [UCI protocol description](https://www.shredderchess.com/chess-features/uci-universal-chess-interface.html)

## License

MIT (see `LICENSE`). See `CHANGELOG.md` for the history of every change,
including experiments that were left off.
