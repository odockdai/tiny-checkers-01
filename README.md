# tiny-checkers-01

[![make.fun · tiny-checkers-01-run-20261201](https://make.fun/badge/tiny-checkers-01-run-20261201.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![rank](https://make.fun/badge/tiny-checkers-01-run-20261201/odockdai/tiny-checkers-01/rank.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![reward](https://make.fun/badge/tiny-checkers-01-run-20261201/odockdai/tiny-checkers-01/reward.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)

Entry for the make.fun bounty [tiny-checkers-01-run-20261201](https://make.fun/bounty/tiny-checkers-01-run-20261201): a checkers engine in at most 4,096 bytes of Python.

main.py is the whole engine, LZMA-packed by makefun compress from the readable source. Python 3.13 standard library only.

## Engine architecture

A bitboard alpha-beta search in pure Python: iterative deepening negamax with principal-variation search, a transposition table, late-move reductions, capture extensions and move ordering by table hit, captures and square centrality. The evaluation is a small dual-perspective neural network in the NNUE style: one hidden layer of SCReLU units over piece-type-and-square features, its first-layer weights shared between the two sides' perspectives. The network state is a set of accumulator lanes packed into the limbs of one large integer, updated incrementally as pieces move, are captured or crown, so re-evaluation is a handful of big-integer additions plus one multiply-accumulate over the hidden units. Weights are quantized to small integers stored as a string in the program. Positions deep into the no-capture count are scored toward the draw as the count climbs, pressing a winning side to make progress. Node budgets adapt to the opponent, and shrink deep into long games so the per-move wall clock is never at risk.

## Training

The network is trained by supervised distillation: positions reached in games played from the ballot openings are labeled with the result of a deep search by a strong reference engine, and the network is fit to those labels mixed with exact three- and four-piece endgame tablebase results. The weights are then quantized onto the small integer grid the shipped arithmetic uses, so the packed network evaluates positions almost exactly as the full-precision one.

## Determinism

The search never reads a clock: every decision follows from the position, the move count and the opponent label the env reports, so a replay of the same game makes the same moves byte for byte. Time safety comes from the node budgets alone, sized so the slowest move stays far under the ten-second wall.
