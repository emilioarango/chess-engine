# Frozen v1 engine (reference only)

These five files are byte-for-byte copies of the original engine at commit
`45d087f897d9c355c0821cfc462e57b49e0443bc` ("Update repository URL in README").

**Do not edit them.** They exist so later versions can be measured against
the original. Benchmarks and the match runner load them in a separate
subprocess with `cwd=baseline/v1`, so their module names (`board`, `moves`,
...) never collide with the working tree. Known v1 bugs, such as
`find_best_move` returning `None` when every move allows mate and printing
to stdout, are handled by adapters outside this directory, never by
changing these files.

Verify integrity:

    for f in board.py moves.py search.py evaluate.py main.py; do
      git show 45d087f:$f | cmp - baseline/v1/$f && echo "$f ok"; done
