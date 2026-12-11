# bench — re-measure the numbers, do not retype them

`docs/FINDINGS.md` is the authority for every figure the README quotes, and
`tools/check-claims.py` makes sure a quoted figure exists there. Neither can tell you
whether the figure is still **true**. The throughput table was measured once, by hand;
a hand-measured number drifts silently — a codec release, a different machine, a different
block size, and the table becomes fiction that passes every gate.

So the measurement has a harness: hyperfine, fixed warmup, fixed run count, JSON export, and
a table generated from the result instead of typed beside it.

## Use

```sh
# one blob, not a directory — gzip/xz/zstd refuse directories and tarring first
# would measure tar
cat $(git ls-files '*.py') > /tmp/corpus.txt

python bench/bench.py --corpus /tmp/corpus.txt --runs 5
python bench/bench.py --corpus /tmp/corpus.txt --runs 5 --codecs zstd,lzma --engines native
python bench/bench.py --corpus /tmp/corpus.txt --engines native,ziptastic,heavenzip
```

Requires `hyperfine` on PATH (`brew install hyperfine`, `cargo install hyperfine`, or a
static release binary) and `kosh` installed (`pip install -e .`).

## What it prints

| codec | MB/s | packed size | ratio |
|---|---|---|---|
| kosh native zstd | 0.87 | 49869 B | 3.95x |
| kosh native lzma | 0.67 | 46206 B | 4.27x |
| gzip -9 | 9.28 | 52709 B | 3.74x |
| zstd -19 | 3.43 | 46485 B | 4.24x |
| zip -9 | 9.16 | 52858 B | 3.73x |

That run is from 2026-12-11, 197,094 bytes of this project's own Python sources, 5 runs each
after one warmup, on a 4-vCPU container. It reproduces the order of magnitude in
`FINDINGS.md` (kosh zstd 19 at ~1 MB/s, gzip an order faster) — which is the point: the
harness is a check on the published table, not a new claim.

## Rules this harness keeps

- **It never edits `FINDINGS.md`.** A harness that writes into the authority document can
  quietly change a published claim. It prints; a human moves the numbers, and the diff shows
  the move.
- **It refuses a directory corpus** instead of silently measuring something else.
- **A failed command is reported as `failed`**, never as a zero or a blank that reads like a
  measurement.
