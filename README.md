# ♟ Chess Engine: Python from Scratch

A complete chess engine in pure Python, written to be read and learned from.
It plays in the terminal or in any UCI chess GUI. It uses no dependencies
beyond the standard library and no code from other engines.

Version 2 adds a tested rules core, a real search (iterative deepening,
quiescence, transposition table, move ordering), a tapered evaluation and a
UCI front end. Version 3 keeps that engine and adds correctness fixes, a
faster move generator, and a small tempo bonus. Search features that did
not win matches stay in the tree and default off. Every strength claim
below comes from matches you can rerun.

---

## Requirements

Python **3.11 or newer**. Tested on 3.11.18, 3.12.3 and 3.13.18 (Linux). No
other dependencies.

Earlier versions claimed Python 3.7+. That was never verified, and 3.7–3.10
were not available to test.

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
stalemate, threefold repetition, the fifty-move rule or insufficient
material. With nobody to claim them, repetition and fifty-move draws end the
game automatically.

The engine's score is always shown from **White's** point of view: "Mate in
2" next to a Black move means White mates.

## Using it in a chess GUI (UCI)

Add a new UCI engine in your GUI (Arena, Cute Chess, BanksiaGUI and so on)
with the command:

```bash
python3 /path/to/chess-engine/uci.py
```

Supported: `uci`, `isready`, `ucinewgame`, `setoption name Hash value <MB>`,
`position startpos|fen ... [moves ...]`, `go` with `depth`, `movetime`,
`wtime`/`btime`/`winc`/`binc`/`movestogo` or `infinite`, `stop` and `quit`.
The search runs in a background thread, so `stop` and `isready` are answered
while it thinks. In clock games it spends about the remaining time ÷ 30 plus
80% of the increment, and never more than half the remaining time.

Not supported: pondering, MultiPV, `searchmoves`, `go nodes`.

**Testing status:** tested with scripted command sessions
(`tests/test_uci.py`) and a 60-game stress match through `uci.py` (0
errors). It has **not yet been tested in a real GUI**.

---

## Project structure

```
board.py      Board state, FEN parsing and validation, make/undo, king squares, Zobrist hash
zobrist.py    Zobrist hash keys (fixed seed) and full recalculation
moves.py      Attack tables, check detection, legal move generation
rules.py      Game-ending rules: mate, stalemate, repetition, fifty moves, dead positions
evaluate.py   Static evaluation; all weights in one WEIGHTS section
search.py     Iterative deepening alpha-beta, quiescence, ordering, time control
tt.py         Transposition table
main.py       Terminal game
uci.py        UCI front end
bench.py      Benchmark (fixed positions and depth)
tools/        match.py (engine matches), engine_adapter.py, overshoot.py, tactics.py
tests/        unittest suite (perft, rules, search, evaluation, UCI, ...)
baseline/v1/  Frozen copy of the original engine, for comparison only
baseline/v2/  Frozen copy of the v2 engine, for comparison only
bench/results/, matches/   Recorded benchmark and match results (JSON)
```

## How it works

### Board and moves
The board is an 8×8 list of characters: uppercase for White, lowercase for
Black, `.` for empty. `make_move` saves what `undo_move` needs and updates
the king squares and the Zobrist hash incrementally. Move generation produces
pseudo-legal moves from precomputed knight, king and sliding-ray tables, then
keeps those that do not leave the king in check. It passes the standard
perft counts.

### Rules
`rules.py` is shared by the game and the search, so they always agree. A
position's identity for repetition follows FIDE: same pieces, side to move,
castling rights and *possible* en-passant captures.

### Search
- **Alpha-beta minimax** with scores from White's point of view.
- **Mate scores** are `MATE - ply`, so shorter mates are preferred and a
  legal move is always returned.
- **Iterative deepening** searches depth 1, 2, 3, ... and returns the best
  move of the last completed depth when time runs out.
- **Quiescence search** continues through captures and queen promotions at
  the horizon, so the engine does not stop halfway through an exchange. It
  never "stands pat" (takes the static score) when in check.
- **Transposition table:** Zobrist-keyed and fixed-size, with depth, bound
  flag and best move. Mate scores are stored relative to the node.
  Repetition and fifty-move draws are protected from stale cached scores.
- **Move ordering:** transposition-table move, captures (most valuable
  victim first), promotions, killer moves, history heuristic.

### Evaluation
Each term has a middlegame and an endgame value, blended by the remaining
material (tapered evaluation):
- material and piece-square tables, with a separate endgame king table that
  centralises the king;
- passed, doubled and isolated pawns (cached by pawn placement);
- bishop pair;
- rooks on open and semi-open files;
- mobility and king safety: implemented but **off by default**
  (`evaluate.USE_MOBILITY`, `evaluate.USE_KING_SAFETY`), because 60-game
  matches showed no benefit at about 20% speed cost.

Mirroring the board and swapping colours exactly negates the score (tested).

---

## Tests

```bash
python3 -B -m unittest discover -s tests -v
```

The suite has 126 tests and runs in about 25 s. It covers:
- perft on five reference positions;
- make/undo of every special move;
- incremental vs full Zobrist hashing;
- mate distances against an independent brute-force solver;
- draw rules and their precedence;
- FEN and CLI validation;
- time limits;
- transposition-table safeguards (each fails when its safeguard is removed);
- evaluation symmetry;
- UCI sessions.

Tactical suite: 17 positions whose solutions come from independent
brute-force solvers, not from the engine.

```bash
python3 -B tools/tactics.py
```

v2 and v1 both solve all 17 at the minimum depth each needs, so the suite
checks correctness rather than separating their strength.

## Benchmarks

```bash
python3 -B bench.py --depth 4 --repeat 3            # current engine
python3 -B bench.py --engine v1 --depth 4           # frozen original
python3 -B tools/overshoot.py                       # time-limit overshoot
```

Results on the test VM (Intel Xeon @ 2.30 GHz, 4 cores; best of 3):

| Python | Depth-4 bench (8 positions) | Positions/s |
|---|---|---|
| 3.11 | 9.34 s | 19,499 |
| 3.12 | 9.36 s | 19,453 |
| 3.13 | 9.55 s | 19,058 |

The original v1 took 13.7–16.3 s for the same depth, but the numbers are
not comparable: v2's depth 4 includes quiescence search, a much deeper and
more accurate search. Position counts include both full-width and
quiescence positions (182,065 in total at depth 4). Per-position results
are written to `bench/results/*.json` with `--json`.

Time limits (`tools/overshoot.py`, 0.1/0.5/1.0 s on all 8 positions): worst
overshoot 3.1 ms. Through UCI, end-to-end (`go movetime` to `bestmove`):
1–7 ms.

## Strength: measured match results

```bash
python3 -B tools/match.py --engines v3 v2 --movetime 0.3 --games 60 --seed 1 --workers 4
python3 -B tools/match.py --engines v2 v1 --movetime 0.3
```

`--workers N` plays independent opening pairs at once. The seed fixes the
opening order before any game starts.

Each opening is played from both colours at equal time per move and
refereed by `rules.py`. The report gives wins, draws, losses, errors,
adjudications and an Elo difference with a 95% Wilson confidence interval.

v3 results below were measured on this cloud VM (Intel Xeon, 4 cores,
Python 3.12.3) and recorded in `matches/*.json`. Scores are match scores,
not an absolute rating. The paired interval treats each opening's two
games as one sample.

| Match | Games | Time/move | Result (first engine) | Score | Paired 95% CI |
|---|---|---|---|---|---|
| **v3 vs frozen v2** | 60 | 0.3 s | **+34 =16 −10** | **0.700** | **0.608–0.792** |
| v3 vs frozen v2 | 20 | 0.3 s | +10 =6 −4 | 0.650 | 0.468–0.832 |
| v3 vs frozen v2 | 20 | 1.0 s | +9 =2 −9 | 0.500 | 0.237–0.763 |
| **v3 vs frozen v1** | 60 | 0.3 s | **+59 =0 −1** | **0.983** | **0.951–1.000** |

The 0.3 s match against frozen v2 supports a gain: the paired interval
stays above 0.5. The 20-game screen at 1.0 s scored 0.500, so that longer
clock was not extended. At 1.0 s, v3 averaged depth 4.25 on the bench
positions, with no fallbacks and a worst overshoot of 2.3 ms. Timed
tactics were 15/17 at 0.2 s and 17/17 at 1.0 s. Fixed-depth tactics were
17/17. Peak RSS was about 39 MB. Engine errors in the matches above: 0.

The depth-4 bench of this v3 is 228,928 nodes in 13.44 s (17,039 nps),
best of 3. Record: `bench/results/v3-final-py312.json`.

Historical v2 results on an earlier VM, kept for comparison:

| Match | Games | Time/move | Result (first engine) | Score (95% CI) | Elo diff. (95% CI) |
|---|---|---|---|---|---|
| **v2 (final) vs v1 (original)** | 60 | 0.3 s | **+59 =1 −0** | 0.992 (0.925–0.999) | **+830 (+437 to +1224)** |
| v2 end of Phase 3 vs v1 (preliminary) | 20 | 0.3 s | +20 =0 −0 | 1.000 (0.839–1.000) | ≥ +287 |
| v2 Phase 4 eval vs Phase 3 eval | 20 | 0.2 s | +13 =3 −4 | 0.725 (0.506–0.872) | +168 (+4 to +333) |
| Phase 4 with vs without mobility | 60 | 0.2 s | +24 =7 −29 | 0.458 (0.339–0.583) | −29 (−116 to +58) |
| Phase 4 with vs without king safety | 60 | 0.2 s | +23 =12 −25 | 0.483 (0.362–0.607) | −12 (−99 to +75) |

How fair is v2 vs v1? v1 has only a fixed-depth search that cannot be
interrupted, so its adapter (`tools/engine_adapter.py`) deepens it from
outside and starts a new depth only if it should finish in time. As a
result v1 averaged 0.27 s per move against v2's 0.31 s. Its known bug
(returning no move when every move loses to mate) was covered by playing
its first legal move, which happened 74 times, always in lost positions.
v1 itself was not modified.

To reproduce a row, for example the ablation:

```bash
python3 -B tools/match.py --engines "v2|evaluate.USE_MOBILITY=True" v2 --movetime 0.2
```

These are **relative** results between versions of this engine on one
machine. They are not an absolute rating: that would need games against
calibrated opponents, which have not been played. The old README's Elo
table was not based on any measurement and has been removed.

## Known limits
- **Speed:** pure Python searches about 17,000 positions per second on this
  VM after the v3 quiescence correctness fixes, a few plies deep in typical
  middlegames. The older 20,000 nps figure was v2 on an earlier VM.
- **Very short time limits in very tactical positions:** at 0.05–0.30 s,
  2 of 8 bench positions still fell back to the capture-ordered first move.
  At 1.0 s there were no fallbacks.
- **Quiescence** now scores stalemate after a capture and generates quiet
  underpromotions. Delta pruning and SEE pruning are implemented and off.
- **The transposition table** can still reuse a score that depended on a
  repetition deeper in the tree (graph-history interaction). The root and
  the fifty-move window are protected.
- **Weights are hand-set, not tuned.** Mobility and king safety stayed off
  after new 20-game screens scored 0.450 and 0.425. Texel tuning was
  skipped because no legal documented dataset was available.
- **UCI** reports the principal variation, seldepth, and hashfull, and
  accepts `go nodes`. It has no pondering or MultiPV, has not been tested
  in a GUI, and its hash size is approximate.
- **Search options left off:** PVS, aspiration windows, late move
  reductions, and null-move pruning. Each is in the tree with the match
  that rejected it recorded in `CHANGELOG.md`.

## Possible next steps
Pin-aware legal move generation, a cheaper evaluation scan, and Texel
tuning if a legal documented dataset becomes available.

## Resources
- [Chess Programming Wiki](https://www.chessprogramming.org/): perft
  numbers, search and evaluation techniques.
- [UCI protocol description](https://www.shredderchess.com/chess-features/uci-universal-chess-interface.html)

## License
All rights reserved (see `LICENSE`). See `CHANGELOG.md` for the history of every change,
including those that did not help.
