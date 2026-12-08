# Air-Gapped RAG Benchmarks

This directory contains a reproducible, offline benchmark for the local RAG
pipeline described in the repository README. It exists to replace anecdotal
performance claims with measured results and to evaluate citation quality and
abstention separately from latency.

The benchmark uses only synthetic, non-confidential contract text generated from
code in [`corpus.py`](corpus.py). No external services or cloud APIs are used.

## Contents

| Path | Purpose |
|---|---|
| `corpus.py` | Deterministic synthetic contract generators (demo corpus + 6-page benchmark corpus). |
| `questions.json` | Predefined questions, expected answer text, expected physical pages, and absent terms. |
| `run_benchmark.py` | Benchmark harness that uploads, indexes, queries, scores, and writes reports. |
| `results/` | Generated JSON and Markdown reports (one pair per run). |

## What is measured

| Area | Metric |
|---|---|
| Ingestion | PDF upload + text extraction duration (seconds) |
| Indexing | Chunking, `nomic-embed-text` embedding, and LanceDB insert duration (seconds) |
| Query latency | End-to-end `/api/v1/answer` wall time: mean, median, p95, min, max, stdev |
| Memory | Harness process peak RSS (high-water mark) and Ollama model memory from `/api/ps` |
| Answer quality | Expected answer substring present, evidence flagged sufficient |
| Citation quality | Expected physical page present in returned sources; citation precision |
| Abstention | Exact `"Not found in records"`, `evidence_sufficient=false`, zero sources |
| Repetition | Per-run and aggregate results across `--runs` independent runs |

Ingestion, indexing, latency, answer quality, citation quality, and abstention
are reported separately. A fast wrong answer is still a failure.

## Prerequisites

1. Complete the backend setup from the main README (`uv venv`, `uv pip install -e ".[dev]"`).
2. Install and start Ollama locally.
3. Pull the models under test:

   ```bash
   ollama pull nomic-embed-text
   ollama pull gemma4:12b
   ```

4. Keep Ollama running (`ollama serve`) while the benchmark executes.
5. On macOS, prevent idle sleep during the run so wall-clock timings are not
   inflated by system suspension:

   ```bash
   caffeinate -dimsu backend/.venv/bin/python benchmarks/run_benchmark.py --local
   ```

The benchmark does not need a running FastAPI server in its default in-process
mode, and it does not require internet access once the models are present.

## Running

From the repository root:

```bash
# Default: 3 independent runs, one warm-up query per run, in-process FastAPI
backend/.venv/bin/python benchmarks/run_benchmark.py --local

# Evaluate an already-running backend instead
backend/.venv/bin/python benchmarks/run_benchmark.py --url http://127.0.0.1:8000

# Quick smoke test on two questions with one run
backend/.venv/bin/python benchmarks/run_benchmark.py --local --runs 1 --only q01,q05
```

Useful options:

| Option | Default | Description |
|---|---|---|
| `--runs` | `3` | Number of independent runs (fresh upload + LanceDB directory each run). |
| `--warmup` | `1` | Warm-up queries per run, excluded from measured latency. |
| `--limit` | `4` | Top-k chunks retrieved per question. |
| `--only` | all | Comma-separated question IDs. |
| `--output` | `benchmarks/results` | Report directory. |
| `--label` | `local` | Filename prefix, e.g. `m4-macos`. |
| `--keep-workdir` | off | Keep per-run uploads and LanceDB data for inspection. |

The harness exits with status `1` if any answer, citation, or abstention check
fails. The JSON report still contains the full evidence.

## Output

Each run writes:

- `<label>-<UTC timestamp>.json` — machine-readable environment, configuration,
  per-run raw results, aggregates, and limitations.
- `<label>-<UTC timestamp>.md` — human-readable report with tables.

Reports intentionally include the hardware, OS, model digests, quantization,
chunking configuration, corpus SHA-256, and evaluation method so a result can be
reproduced and compared fairly.

## Pass criteria

For an answerable question, all of the following must hold:

1. The answer contains one of the expected substrings (case-insensitive).
2. At least one returned source cites an expected physical page.
3. Every cited source belongs to the benchmark document.
4. `evidence_sufficient` is `true`.

For an unanswerable question:

1. The answer is exactly `"Not found in records"`.
2. `evidence_sufficient` is `false`.
3. No sources are returned.

Citation precision (the share of cited pages that were expected) is reported as
a diagnostic, not a pass/fail gate, because adjacent continuation chunks can be
legitimately cited.

## Adding questions

Edit `questions.json` and keep the corpus and expected evidence in sync:

- Answerable questions need `expected_any` (acceptable answer substrings) and
  `expected_pages` (1-indexed physical pages containing the evidence).
- Unanswerable questions need `absent_terms` that must not appear anywhere in
  the corpus.
- Bump `corpus_version` (and `BENCHMARK_CORPUS_VERSION` in `corpus.py`) when the
  contract text or layout changes.

`backend/tests/test_benchmark_corpus.py` verifies determinism, page layout,
expected evidence, and absent terms without requiring Ollama.

## Interpretation

Latency and memory numbers are specific to the machine, OS, model version,
quantization, and context length recorded in each report. Do not compare numbers
across different hardware or model builds as if they were interchangeable. See
[`docs/benchmarks.md`](../docs/benchmarks.md) for the methodology, a recorded
baseline, and limitations.
