# Frozen v2 engine (reference only)

These nine files are byte-for-byte copies of the v2 engine at commit
`500d5dc5d367546a203a055aed41b9932acf14bd` ("Merge pull request #1: chess engine v2").

**Do not edit them.** They exist so v3 can be measured against v2.
Benchmarks and the match runner load them in a separate subprocess with
`cwd=baseline/v2`, so their module names (`board`, `moves`, ...) never
collide with the working tree.

Verify integrity:

    for f in board.py zobrist.py moves.py rules.py evaluate.py search.py tt.py main.py uci.py; do
      git show 500d5dc:$f | cmp - baseline/v2/$f && echo "$f ok"; done
