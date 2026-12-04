# tiny-checkers-01

[![make.fun · tiny-checkers-01-run-20261201](https://make.fun/badge/tiny-checkers-01-run-20261201.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![rank](https://make.fun/badge/tiny-checkers-01-run-20261201/odockdai/tiny-checkers-01/rank.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![reward](https://make.fun/badge/tiny-checkers-01-run-20261201/odockdai/tiny-checkers-01/reward.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)

Entry for the make.fun bounty [tiny-checkers-01-run-20261201](https://make.fun/bounty/tiny-checkers-01-run-20261201): a checkers engine in at most 4,096 bytes of Python.

main.py is the whole engine (LZMA-packed by makefun compress from the readable source). Python 3.13 standard library only.

## Engine architecture

The engine is a bitboard alpha-beta search in pure Python:

- 32-bit integer bitboards for black, white and kings; the move generator
  enumerates forced captures first, as the rules require.
- Iterative deepening negamax with alpha-beta pruning, a transposition table
  keyed on the full position, capture extensions so a leaf is never a position
  with a capture pending, and move ordering by table hit, captures and history.
- The evaluation is material plus piece-square tables, with a trade term that
  magnifies a material lead as pieces come off the board. A single legal move
  is played at once, without spending any search budget.
- Node budgets adapt to the opponent the house seeds: weaker opponents get a
  small fixed budget, the strong ones a larger one, and the budget shrinks as
  the game runs long so the per-move wall clock is never at risk.

main.py is LZMA-packed from the readable source with `makefun compress`, since
the whole program must fit 4,096 bytes.

## Determinism

The search never reads a clock: every decision follows from the position, the
move count and the opponent label the env reports, so a replay of the same game
makes the same moves byte for byte. Time safety comes from the node budgets
alone, sized so the slowest move stays far under the ten-second wall.
