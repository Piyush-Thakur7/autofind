# Discovery benchmark · 1.4.0

## What changed

The v1.3 agent instructions requested JSON payloads for up to 15 skills and 3 candidates. The v1.4 default emits a compact shortlist and resolves paths only on request (`--details` or `resolve`). The comparison below runs the **same v1.4 ranker** across all modes and simulates the prior fixed-count JSON format (`fixed15Json`); it is not a historical run of the v1.3 executable.

## Windows 11 measurements (CPython 3.14.3, `amd64`)

Measured in-process across 32 labelled English development queries (`P@5` denominator is 5 even when fewer results are returned; `1.25` expected skills/query on average puts the `P@5` ceiling at `0.2500`). Latency below covers index/cache load through serialization; end-to-end CLI subprocess startup is reported separately.

| Skills | Mode | Mean bytes | Mean skills | P@5 | R@5 | MRR@5 | Median ms | p95 ms |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 420 | Fixed JSON (15 + 3 tools) | 3787.5 | 9.53 | 0.2500 | 1.0000 | 0.9766 | 5.43 | 8.26 |
| 420 | Eco | 139.1 | 1.41 | 0.2188 | 0.9219 | 0.9766 | 5.30 | 9.99 |
| 420 | Balanced (default) | 161.8 | 1.78 | 0.2500 | 1.0000 | 0.9766 | 6.46 | 11.37 |
| 420 | Deep | 594.2 | 12.03 | 0.2500 | 1.0000 | 0.9766 | 6.37 | 9.13 |
| 420 | Balanced without cache | 161.8 | 1.78 | 0.2500 | 1.0000 | 0.9766 | 20.37 | 23.62 |
| 1000 | Fixed JSON (15 + 3 tools) | 3811.6 | 9.62 | 0.2500 | 1.0000 | 0.9792 | 9.78 | 19.52 |
| 1000 | Eco | 140.0 | 1.44 | 0.2188 | 0.9219 | 0.9792 | 10.58 | 17.25 |
| 1000 | Balanced (default) | 165.0 | 1.84 | 0.2500 | 1.0000 | 0.9792 | 10.35 | 17.21 |
| 1000 | Deep | 596.0 | 12.12 | 0.2500 | 1.0000 | 0.9792 | 10.88 | 13.36 |
| 1000 | Balanced without cache | 165.0 | 1.84 | 0.2500 | 1.0000 | 0.9792 | 44.29 | 57.89 |
| 5000 | Fixed JSON (15 + 3 tools) | 3837.7 | 9.69 | 0.2500 | 1.0000 | 0.9792 | 41.33 | 59.36 |
| 5000 | Eco | 140.0 | 1.44 | 0.2188 | 0.9219 | 0.9792 | 40.13 | 91.98 |
| 5000 | Balanced (default) | 163.2 | 1.78 | 0.2500 | 1.0000 | 0.9792 | 40.54 | 65.86 |
| 5000 | Deep | 603.4 | 12.19 | 0.2500 | 1.0000 | 0.9792 | 46.52 | 83.64 |
| 5000 | Balanced without cache | 163.2 | 1.78 | 0.2500 | 1.0000 | 0.9792 | 303.08 | 438.84 |

## Subprocess CLI startup vs in-process latency (420 skills, 10 queries)

Measuring a fresh `python -I -B autofind.py query ...` process per call includes Python interpreter startup, flag parsing and stdio setup alongside query ranking:

| Subprocess mode | Runs | Mean bytes | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| Cold (`--no-cache`, compact) | 10 | 245.4 | 288.59 | 388.55 |
| Warm (cached, compact) | 10 | 245.4 | 219.20 | 258.14 |
| Warm (cached, `--json`) | 10 | 1700.3 | 198.92 | 214.31 |

## Unseen held-out evaluation (16 queries at 420 skills, `balanced`)

Evaluated without tuning the ranker on these prompts (includes multi-intent tasks, mixed Hinglish/English prompts and 3 non-coding abstention prompts):

- **Coding / site tasks (13 queries):** `P@5 = 0.3538`, `R@5 = 0.9231`, `MRR@5 = 0.9038`, `meanBytes = 233.8`, `meanReturned = 3.54`, `medianMs = 8.51`, `p95Ms = 27.13`.
- **Non-coding abstention (3/3):** `0` false-positive skills or catalog tools returned on `"best places to visit in goa"`, `"cricket match score yesterday"` and `"homemade pasta tomato sauce recipe"`.
- **Observed misses (2/13):**
  - `"build analytics dashboard ui in react and verify mobile viewport"` missed `playwright-browser-qa` (5 frontend/UI/a11y skills ranked higher within the 5-slot window).
  - `"fetch official nextjs app router docs and remember architecture"` missed `mcp-memory-graph` (`"remember"` has no lexical overlap with `"persist memory graph"` without semantic synonyms).

## Reference Linux snapshot (CPython 3.12.16, 32 labelled queries)

Previously measured on Linux before the Windows RC verification run (without held-out or subprocess splits): at 420 / 1,000 / 5,000 skills, `balanced` emitted `175.6` / `176.6` / `169.7` mean bytes (vs `4480.6` / `4483.9` / `4499.4` fixed JSON) with median latency `8.94` / `35.98` / `103.09 ms` (vs `29.94` / `96.37` / `409.33 ms` without cache). Full Linux and Windows JSON records live in [benchmark.json](benchmark.json).

## Limitations

- Larger scales add deterministic distractors rather than 5,000 independently authored skills.
- Real host agent context-token savings and end-task quality across Antigravity, Claude Code and Codex require manual evaluation per [RELEASE.md](RELEASE.md).

Reproduce with `py -3 scripts/benchmark.py` (Windows) or `python3 scripts/benchmark.py` (macOS/Linux).
