# Benchmark Methodology and Baseline

This document describes how Air-Gapped RAG is benchmarked, how to reproduce the
measurement, and what the recorded baseline does and does not show. The harness
lives in [`benchmarks/`](../benchmarks); it uses only synthetic, non-confidential
contract text and local Ollama models.

The benchmark exists because the five-query demonstration is a regression test,
not a performance or quality evaluation. Claims about latency, memory, citation
accuracy, or abstention should come from a recorded run with its evaluation
conditions attached.

---

## What is measured

Each independent run performs the full local pipeline:

1. Generate the deterministic 6-page synthetic contract from code.
2. Upload it to `/api/v1/documents/upload` (header validation, PyMuPDF text
   extraction, local persistence).
3. Index it at `/api/v1/documents/{id}/index` (page-aware chunking,
   `nomic-embed-text` embeddings, LanceDB insert).
4. Ask every predefined question through `/api/v1/answer` (query embedding,
   vector retrieval, continuation expansion, Gemma 4 12B generation, server-side
   citation validation).

| Area | Metric | How it is captured |
|---|---|---|
| Ingestion | Upload + extraction duration | Wall time around the upload request |
| Indexing | Chunking + embedding + LanceDB insert duration | Wall time around the index request |
| Query latency | End-to-end answer duration | Wall time around each answer request |
| Client memory | Process peak RSS | `resource.getrusage(RUSAGE_SELF).ru_maxrss` |
| Model memory | Ollama process RSS and `/api/ps` size/VRAM | `ps` over Ollama/llama-server processes; `/api/ps` snapshot |
| Answer accuracy | Expected substring present | Case-insensitive normalized comparison |
| Citation correctness | Expected physical page cited | Returned `sources[].page_number` |
| Citation precision | Share of cited pages that were expected | Diagnostic, not a pass gate |
| Abstention | Strict refusal with no citations | Answer text, `evidence_sufficient`, `sources` |
| Repeatability | Per-run and aggregate results | Independent runs with fresh storage |

Latency, ingestion, indexing, answer quality, citation quality, and abstention
are reported separately. A fast but ungrounded answer fails.

---

## Corpus and questions

`benchmarks/corpus.py` generates a 6-page Master Services Agreement between two
fictional companies. It contains payment milestones, performance tiers, a
liability cap, confidentiality, indemnification, intellectual property,
governing law, arbitration, notices, insurance, assignment, and signatures. The
text is generated with fixed layout and no PDF `/ID`, so repeated generation is
byte-identical for a given PyMuPDF version.

`benchmarks/questions.json` defines 16 questions:

- 12 answerable questions across numeric values, durations, entities, and
  clauses. Each names the physical page that contains the evidence and one or
  more acceptable answer substrings.
- 4 unanswerable questions covering foreign law, personal data, an absent
  clause (source code escrow), and an absent regulation (GDPR). Each names terms
  that must not appear anywhere in the corpus.

`backend/tests/test_benchmark_corpus.py` verifies determinism, the page layout,
that every expected answer really appears on its expected page, and that every
absent term is really absent. This keeps the benchmark inputs honest without
requiring Ollama.

---

## Pass criteria

An answerable question passes only when all of these hold:

1. The answer contains an expected substring.
2. At least one returned source cites an expected physical page.
3. Every returned source belongs to the benchmark document.
4. `evidence_sufficient` is `true`.

An unanswerable question passes only when:

1. The answer is exactly `"Not found in records"`.
2. `evidence_sufficient` is `false`.
3. `sources` is empty.

Citation precision is reported but not required to be 100%, because the
continuation-expansion step can legitimately cite an adjacent chunk on the same
or next page. Unexpected pages are still visible in the JSON report.

---

## Recorded baseline

Recorded on 2026-12-08 with `--local --runs 3 --warmup 1` (full report:
[`benchmarks/results/m4-macos-20261208T074226Z.md`](../benchmarks/results/m4-macos-20261208T074226Z.md), raw data in the
matching `.json`).

| Field | Value |
|---|---|
| Machine | Apple M4, 24 GB unified memory, macOS 27.2 |
| Ollama | 0.40.16 |
| Models | `gemma4:12b` (11.9B, Q4_K_M, digest `6114515d63c1`), `nomic-embed-text` (137M, F16, digest `0a109f422b47`) |
| Corpus | 6-page synthetic MSA, 16 questions (12 answerable, 4 unanswerable) |

| Metric | Result |
|---|---|
| Overall pass rate | 100% (48 of 48 question runs) |
| Answer accuracy (answerable) | 100% |
| Citation hit rate (answerable) | 100% |
| Correct abstention (unanswerable) | 100% |
| Query latency mean / median / p95 | 23.0 s / 21.4 s / 41.1 s |
| Upload + extraction (mean) | 0.05 s |
| Indexing (mean) | 0.75 s |
| Warm-up query, including model load (mean) | 41.2 s |
| Peak client RSS | 194 MB |
| Peak Ollama process RSS | 10.7 GB |

These numbers describe this one machine and model build only. Run 1 was
noticeably slower than runs 2 and 3 (525 s versus about 290 s of evaluation
time), so single-run timings on a cold machine will look worse than the median.

---

## Reproducing the baseline

Prerequisites are the backend environment, a running Ollama, and the two models
under test:

```bash
ollama pull nomic-embed-text
ollama pull gemma4:12b
ollama serve
```

Run from the repository root:

```bash
# macOS: keep the machine awake so wall-clock timings are not inflated by sleep
caffeinate -dimsu backend/.venv/bin/python benchmarks/run_benchmark.py \
  --local --runs 3 --warmup 1 --label m4-macos
```

On Linux, omit `caffeinate` and disable idle sleep by other means. The harness
uses isolated temporary upload and LanceDB directories per run, so runs do not
contaminate each other. To evaluate a running server instead, replace `--local`
with `--url http://127.0.0.1:8000`.

The command writes a JSON report and a Markdown report to
`benchmarks/results/`. Both include the hardware, OS, model digests,
quantization, chunking configuration, corpus SHA-256, raw per-question results,
aggregates, and limitations.

---

## How to read the numbers

- **They are hardware- and build-specific.** Latency and memory depend on the
  CPU/GPU, unified memory, OS, Ollama version, model digest, quantization,
  context length, and whether the model was already resident. Do not compare
  numbers across machines as if they were interchangeable.
- **The first run is not steady state.** One warm-up query per run is excluded
  from measured latency; its duration is reported separately as `warmup_s` and
  includes model loading when the model is cold.
- **Quality is not a proxy for speed.** Report answer accuracy, citation hit
  rate, and abstention alongside latency.
- **Memory is reported from two angles.** Client RSS covers the FastAPI process.
  Ollama process RSS covers the model runners; `/api/ps` is also recorded but
  can omit split main/assistant runners. Neither is an exact allocation profile
  or total system memory.
- **The corpus is small and synthetic.** It tests page-accurate retrieval and
  refusal, not large-corpus scaling, OCR, concurrency, or sustained load.

---

## Limitations

- One synthetic 6-page contract, one document per run, digital text only. OCR
  and scanned-document performance are not measured.
- One machine, OS, model family, and quantization per recorded report.
- Sequential queries with a fixed order; no concurrency, batching, or
  long-running load test.
- LLM output can vary slightly across runs even at temperature 0.
- The corpus is generated with PyMuPDF; byte-level hashes can change across
  PyMuPDF versions even when the extracted text is unchanged.
- The benchmark measures the backend API, not frontend rendering or browser
  performance.
- No energy, GPU utilization, or token-throughput measurement is recorded.

---

## Relationship to other tests

| Check | Command | Requires Ollama |
|---|---|---|
| Demo regression (5 queries) | `backend/.venv/bin/python scripts/demo_air_gapped_rag.py --local` | Yes |
| Benchmark input validation | `uv run pytest tests/test_benchmark_corpus.py` | No |
| Full backend suite | `uv run pytest -v` | No (mocked services) |
| Full benchmark | `backend/.venv/bin/python benchmarks/run_benchmark.py --local` | Yes |
