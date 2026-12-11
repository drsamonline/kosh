#!/usr/bin/env python3
"""bench.py — re-measure the throughput numbers in docs/FINDINGS.md.

SPDX-FileCopyrightText: 2026 Dr Sohil Momin
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0

WHY THIS EXISTS. docs/FINDINGS.md is the authority for every number the README quotes,
and tools/check-claims.py makes sure a quoted figure exists there. Neither of them can
tell you whether the figure is still TRUE. The numbers were measured once, by hand, and a
hand-measured number is a number that drifts silently — a new codec version, a different
machine, a different block size, and the table is fiction that passes every gate.

So the measurement gets a harness: hyperfine, fixed warmup, fixed run count, JSON export,
and a table generated from the result rather than typed next to it.

    python bench/bench.py --corpus <dir> --runs 5
    python bench/bench.py --corpus <dir> --codecs zstd,lzma --engines native

WHAT THIS DELIBERATELY DOES NOT DO. It does not edit FINDINGS.md. A harness that writes
into the authority document is a harness that can quietly change a published claim. It
prints the table; a human moves the numbers, and the diff shows it.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def corpus_bytes(paths):
    total = 0
    for p in paths:
        if p.is_dir():
            total += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        else:
            total += p.stat().st_size
    return total


def have(cmd):
    return shutil.which(cmd) is not None


def build_commands(corpus, codecs, engines, level, threads, tmp):
    """Every command is a full pack of the same corpus into the same temp dir."""
    cmds = []
    for engine in engines:
        for codec in codecs:
            out = tmp / ("out-%s-%s.kosh" % (engine, codec))
            argv = ["kosh", "pack", str(corpus), "-o", str(out), "--codec", codec,
                    "--level", str(level), "--engine", engine, "--quiet"]
            cmds.append(("kosh %s %s" % (engine, codec), " ".join(_q(a) for a in argv), out))
    if have("gzip"):
        out = tmp / "ref.gz"
        cmds.append(("gzip -9", "gzip -9 -c %s > %s" % (_q(corpus), _q(str(out))), out))
    if have("xz"):
        out = tmp / "ref.xz"
        cmds.append(("xz -9", "xz -9 -T0 -c %s > %s" % (_q(corpus), _q(str(out))), out))
    if have("zstd"):
        out = tmp / "ref.zst"
        cmds.append(("zstd -19", "zstd -19 -T0 -c %s > %s" % (_q(corpus), _q(str(out))), out))
    if have("zip"):
        out = tmp / "ref.zip"
        cmds.append(("zip -9", "zip -9 -q %s %s" % (_q(str(out)), _q(str(corpus))), out))
    return cmds


def _q(s):
    return "'" + str(s).replace("'", "'\\''") + "'"


def run(cmd, runs, warmup):
    """One hyperfine invocation, JSON out. Returns mean seconds, or None on failure."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as fh:
        out_json = fh.name
    argv = ["hyperfine", "--warmup", str(warmup), "--runs", str(runs),
            "--export-json", out_json, "--style", "none", cmd]
    proc = subprocess.run(argv, capture_output=True, text=True)
    try:
        data = json.loads(Path(out_json).read_text())
        return data["results"][0]["mean"]
    except Exception:
        return None
    finally:
        os.unlink(out_json)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re-measure kosh throughput with hyperfine.")
    ap.add_argument("--corpus", required=True, help="file or directory to compress")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--level", type=int, default=9)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--codecs", default="zstd,brotli,lzma")
    ap.add_argument("--engines", default="native")
    a = ap.parse_args(argv)

    if not have("hyperfine"):
        print("hyperfine is not on PATH. Install it: https://github.com/sharkdp/hyperfine",
              file=sys.stderr)
        return 2
    corpus = Path(a.corpus).resolve()
    if not corpus.exists():
        print("corpus not found: %s" % corpus, file=sys.stderr)
        return 2
    if corpus.is_dir():
        print("corpus must be a single FILE, not a directory.\n"
              "gzip/xz/zstd refuse directories, and tarring first would measure tar.\n"
              "Build one blob first, e.g.:\n"
              "  cat $(git ls-files '*.py') > /tmp/corpus.txt", file=sys.stderr)
        return 2
    size = corpus_bytes([corpus])
    if not size:
        print("corpus is empty: %s" % corpus, file=sys.stderr)
        return 2

    codecs = [c.strip() for c in a.codecs.split(",") if c.strip()]
    engines = [e.strip() for e in a.engines.split(",") if e.strip()]
    rows = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for label, cmd, out in build_commands(corpus, codecs, engines, a.level, a.threads, tmp):
            if out.exists():
                out.unlink()
            mean = run(cmd, a.runs, a.warmup)
            if mean is None or mean <= 0:
                rows.append((label, None, None))
                continue
            mbs = (size / 1e6) / mean
            packed = out.stat().st_size if out.exists() else None
            rows.append((label, mbs, packed))

    print()
    print("| codec | MB/s | packed size | ratio |")
    print("|---|---|---|---|")
    for label, mbs, packed in rows:
        if mbs is None:
            print("| %s | failed | - | - |" % label)
        else:
            ratio = ("%.2fx" % (size / packed)) if packed else "-"
            print("| %s | %.2f | %s | %s |" % (label, mbs,
                                               ("%d B" % packed) if packed else "-", ratio))
    print()
    print("corpus: %s (%d bytes) · runs: %d · warmup: %d · level: %d"
          % (corpus, size, a.runs, a.warmup, a.level))
    print("Move these into docs/FINDINGS.md by hand; this harness never edits it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
