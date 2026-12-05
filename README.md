# tiny-checkers-01

Entry for the make.fun bounty [tiny-checkers-01-run-20261201](https://make.fun/bounty/tiny-checkers-01-run-20261201): a checkers engine in at most 4,096 bytes of Python.

main.py is the whole engine (LZMA-packed by makefun compress from the readable source). Python 3.13 standard library only.

## Engine architecture

The engine is a bitboard alpha-beta search in pure Python:

- 32-bit integer bitboards for black, white and kings on a sparse square
  layout; the move generator enumerates forced captures first, as the rules
  require, with capture sequences built by a depth-first walk.
- Iterative deepening negamax with alpha-beta pruning and principal-variation
  search, a transposition table keyed on the full position, late-move
  reductions, capture extensions so a leaf is never a position with a capture
  pending, and move ordering by table hit, captures and square centrality.
- The evaluation is a small dual-perspective neural network in the NNUE style:
  a single hidden layer of SCReLU units over piece-type-and-square features,
  with the first layer's weights shared between the two sides' perspectives.
  The network state is a set of accumulator lanes packed into the limbs of one
  large integer, updated incrementally as pieces move, are captured or crown,
  so a re-evaluation is a handful of big-integer additions plus one multiply-
  accumulate over the hidden units. Weights are quantized to small integers and
  stored as a string inside the program.
- Positions deep into the forty-ply no-capture count are scored toward the
  draw as the count climbs, so a winning side is pressed to make progress and
  a losing side is steered toward the draw. A single legal move is played at
  once, without spending any search budget.
- Node budgets adapt to the opponent the env reports: weaker opponents get a
  small fixed budget, the strongest the largest; the budget shrinks deep into
  long games, so the per-move wall clock is never at risk.

## Training

The network is trained by supervised distillation: positions reached in games
played from the ballot openings are labeled with the result of a deep search
by a strong reference engine, and the network is fit to those labels, mixed
with exact three- and four-piece endgame tablebase results. The weights are
then quantized onto the small integer grid the shipped arithmetic uses, so the
packed network evaluates positions almost exactly as the full-precision one.

main.py is LZMA-packed from the readable source with `makefun compress`, since
the whole program must fit 4,096 bytes.

## Determinism

The search never reads a clock: every decision follows from the position, the
move count and the opponent label the env reports, so a replay of the same game
makes the same moves byte for byte. Time safety comes from the node budgets
alone, sized so the slowest move stays far under the ten-second wall.
