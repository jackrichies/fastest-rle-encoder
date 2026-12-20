# fastest-rle-encoder

[![make.fun · u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/jackrichies/fastest-rle-encoder/rank.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/jackrichies/fastest-rle-encoder/reward.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)

Entry for make.fun's [Fastest Run-Length Encoder bounty](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58):
encode one line of up to 900,000 lowercase letters by run length
(`aaabbc` becomes `a3b2c1`), as fast as possible in Python 3.13,
standard library only. `main.py` reads the single file in
`MAKEFUN_INPUT_DIR` (fallback `/input`) and writes the encoding to
`MAKEFUN_OUTPUT_DIR` (fallback `/output`) with the same base name and
a `.out` extension.

## Method

The announced hidden tests are dominated by per-run cost (eight large
tests with roughly 187k–205k runs each), so the encoder avoids both a
Python loop per run and importing `re`:

- **Main path — bigint boundary mask.** Byte `i` of `x ^ (x >> 8)`
  (with `x` the input as a little-endian integer) is zero exactly
  where a run continues. Translating that to an `0xff` boundary mask
  lets two ANDs split the input, in C, into run pieces (`split` on
  the zeroed boundary bytes) and run letters (`translate` deleting
  the zeroed non-boundary bytes). Output slots are filled by strided
  bytearray assignment — a letter plane plus digit plane(s)
  translated from the piece lengths (slot width 2, or 3 when the
  sample alphabet is tiny and two-digit counts are common). The few
  runs whose count does not fit the slot are spliced in afterwards.
- **Repetitive inputs** (few distinct 256-byte chunks in the sample
  and almost no run crossing a chunk boundary, e.g. alternating or
  alphabet-cycle inputs) take a chunk-dict path: each distinct chunk
  is encoded once and cached, and boundary merges are fixed by
  scanning only equal-boundary positions.
- **A single run** filling the whole input is answered directly.

## Benchmarks

Measured locally on Python 3.12.3 (the grader runs 3.13) on a seeded
synthetic suite mimicking the ten announced hidden-test
distributions. In-process encode time, sum over all ten cases, best
of repeated runs:

| method | total |
| --- | ---: |
| `itertools.groupby` reference | 829 ms |
| regex boundary-split + list comp | 867 ms |
| regex boundary-split + cache map | 693 ms |
| translate-interleave + regex fix | 709 ms |
| pair-table with boundary merge | 2691 ms |
| 8-byte chunk dict with merge | 1051 ms |
| bigint mask, first version | 330 ms |
| **this entry (hybrid)** | **138 ms** |

Whole-process time (`python3 -P -s main.py`, startup and file I/O
included, same suite): 488 ms total for this entry vs 1261 ms for a
groupby program measured beside it. Local startup is unusually heavy
(~27 ms), so absolute numbers will differ on the grader; the ranking
is what these numbers support.

Correctness was fuzzed against a naive encoder on 388 cases: the
public examples, digit-boundary run lengths (9/10/99/100/999/1000/
9999/10000/65536/99999/100000/900000), runs crossing 256-byte chunk
boundaries, alphabets of size 2/3/26, all-singleton and single-run
inputs, and repetitive patterns that trigger the chunk path.

## License

MIT — see [LICENSE](LICENSE).
