# Discovery benchmark · 1.4.1rc1

## What changed

The v1.3 agent instructions requested JSON payloads for up to 15 skills and 3 candidates. The v1.4 line emits a compact shortlist by default and resolves paths only on request (`--details` or `resolve`). In `1.4.1rc1`, `discovery.select()` preserves complementary concept coverers ahead of redundant runner-ups, `query_index.py` adds memory/persistence + pytest synonyms and Hinglish helper stop words, and single-word non-tag tool leakage is filtered (`score > 1.5`).

## Windows 11 measurements (CPython 3.14.3, `amd64`)

Measured in-process across 32 labelled English development queries (`P@5` denominator is 5 even when fewer results are returned; `1.25` expected skills/query on average puts the `P@5` ceiling at `0.2500`). Latency below covers index/cache load through serialization; CLI subprocess startup is reported separately.

| Skills | Mode | Mean bytes | Mean skills | P@5 | R@5 | MRR@5 | Median ms | p95 ms |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 420 | Fixed JSON (15 + 3 tools) | 3737.8 | 9.47 | 0.2500 | 1.0000 | 0.9766 | 4.97 | 7.52 |
| 420 | Eco | 139.1 | 1.41 | 0.2188 | 0.9219 | 0.9844 | 5.20 | 7.87 |
| 420 | Balanced (default) | 160.8 | 1.81 | 0.2500 | 1.0000 | 0.9844 | 5.09 | 8.69 |
| 420 | Deep | 591.0 | 11.97 | 0.2500 | 1.0000 | 0.9766 | 5.41 | 8.48 |
| 420 | Balanced without cache | 160.8 | 1.81 | 0.2500 | 1.0000 | 0.9844 | 17.17 | 19.40 |
| 1000 | Fixed JSON (15 + 3 tools) | 3761.8 | 9.56 | 0.2500 | 1.0000 | 0.9792 | 8.67 | 14.56 |
| 1000 | Eco | 140.0 | 1.44 | 0.2188 | 0.9219 | 0.9844 | 9.62 | 15.88 |
| 1000 | Balanced (default) | 164.1 | 1.88 | 0.2500 | 1.0000 | 0.9844 | 9.37 | 12.84 |
| 1000 | Deep | 592.8 | 12.06 | 0.2500 | 1.0000 | 0.9792 | 9.12 | 14.63 |
| 1000 | Balanced without cache | 164.1 | 1.88 | 0.2500 | 1.0000 | 0.9844 | 37.66 | 41.64 |
| 5000 | Fixed JSON (15 + 3 tools) | 3787.7 | 9.62 | 0.2500 | 1.0000 | 0.9792 | 35.03 | 54.96 |
| 5000 | Eco | 140.0 | 1.44 | 0.2188 | 0.9219 | 0.9844 | 35.75 | 59.55 |
| 5000 | Balanced (default) | 162.3 | 1.81 | 0.2500 | 1.0000 | 0.9844 | 36.95 | 60.59 |
| 5000 | Deep | 600.2 | 12.12 | 0.2500 | 1.0000 | 0.9792 | 43.02 | 68.10 |
| 5000 | Balanced without cache | 162.3 | 1.81 | 0.2500 | 1.0000 | 0.9844 | 191.46 | 292.48 |

## Subprocess CLI startup vs in-process latency (420 skills, 10 queries)

| Subprocess mode | Runs | Mean bytes | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| Cold (`--no-cache`, compact) | 10 | 233.9 | 228.11 | 394.50 |
| Warm (cached, compact) | 10 | 233.9 | 201.49 | 232.42 |
| Warm (cached, `--json`) | 10 | 1539.5 | 225.19 | 260.94 |

## Unseen held-out evaluation (16 queries at 420 skills, `balanced`)

- **Before (`1.4.0`):** `P@5 = 0.3538`, `R@5 = 0.9231`, `MRR@5 = 0.9038`, `2` misses (`playwright-browser-qa`, `mcp-memory-graph`), `3/3` abstention.
- **After (`1.4.1rc1`):** `P@5 = 0.3846`, `R@5 = 1.0000`, `MRR@5 = 0.9103`, **`0` misses**, `3/3` abstention, `226.9 B` mean, `5.97 ms` median (`17.71 ms` p95).

## Independent 108-query evaluation (450 skills, separate corpus & tasks)

Reproduced with `py -3 scripts/eval_independent.py` ([eval_100.json](eval_100.json)):

| Category | Queries | R@5 (`1.4.0`) | R@5 (`1.4.1rc1`) | MRR@5 (`1.4.0`) | MRR@5 (`1.4.1rc1`) | Mean bytes |
|---|---:|---:|---:|---:|---:|---:|
| Single-domain | 38 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 126.3 |
| Multi-intent | 30 | 0.9889 | 0.9889 | 1.0000 | 1.0000 | 193.6 |
| Ambiguous short | 12 | 0.6111 | 0.6111 | 0.8333 | 0.8333 | 246.1 |
| Hinglish mixed | 13 | 1.0000 | 1.0000 | 0.9231 | **0.9615** | 160.7 |
| **All relevant** | **93** | **0.9462** | **0.9462** | **0.9677** | **0.9731** | **168.3** |
| **Unrelated abstention** | **15** | **14/15** | **15/15** | — | — | `3.73 ms` |

## Limitations

- Ambiguous 2-word prompts (`"security check"`, `"slow database"`, `"mobile check"`) still tie or lose to folder-name keyword overlaps when synthetic distractors share identical generic nouns, and cannot disambiguate intent cleanly without clarification (`--deep` or more specific keywords recover them).
- Synthetic distractor scales test ranking throughput rather than 5,000 independently written skills.
- Real host LLM token billing and end-task success depend on the host agent and cannot be inferred from CLI byte counts alone.

Reproduce with `py -3 scripts/benchmark.py` and `py -3 scripts/eval_independent.py`. Machine-readable outputs: [benchmark.json](benchmark.json) · [eval_100.json](eval_100.json).
