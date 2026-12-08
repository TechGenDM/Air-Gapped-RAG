"""Reproducible local RAG benchmark for Air-Gapped RAG.

The harness measures, against the existing Gemma 4 12B + nomic-embed-text
configuration:

* PDF ingestion (upload + text extraction) duration
* Chunk embedding and LanceDB indexing duration
* End-to-end query latency (mean, median, p95, min, max)
* Peak client-process memory and Ollama model memory
* Answer correctness against known physical PDF pages
* Citation correctness against known physical PDF pages
* Strict abstention on unanswerable questions

It runs the real FastAPI application in-process by default (no server needed)
with isolated upload and LanceDB directories per run, so repeated runs do not
contaminate each other. ``--url`` evaluates an already-running backend instead.

Usage:
    backend/.venv/bin/python benchmarks/run_benchmark.py --local --runs 3
    backend/.venv/bin/python benchmarks/run_benchmark.py --url http://127.0.0.1:8000 --runs 3
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
QUESTIONS_PATH = REPO_ROOT / "benchmarks" / "questions.json"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "benchmarks" / "results"

# Allow both ``python benchmarks/run_benchmark.py`` and ``python -m benchmarks.run_benchmark``.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ``resource`` is unavailable on Windows; the project targets macOS/Linux.
try:
    import resource
except ImportError:  # pragma: no cover - Windows only
    resource = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _file_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _run_command(command: list[str], timeout: float = 15.0) -> str | None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _sysctl(name: str) -> str | None:
    if sys.platform != "darwin":
        return None
    return _run_command(["sysctl", "-n", name])


def _cpu_brand() -> str | None:
    if sys.platform == "darwin":
        return _sysctl("machdep.cpu.brand_string")
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            return None
    return platform.processor() or None


def _total_ram_gb() -> float | None:
    raw: int | None = None
    if sys.platform == "darwin":
        value = _sysctl("hw.memsize")
        raw = int(value) if value and value.isdigit() else None
    elif sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    raw = int(line.split()[1]) * 1024
                    break
        except (OSError, ValueError, IndexError):
            raw = None
    if raw is None:
        return None
    return round(raw / (1024**3), 1)


def _gpu_info() -> str | None:
    if sys.platform == "darwin":
        output = _run_command(
            ["system_profiler", "SPDisplaysDataType", "-json"], timeout=20.0
        )
        if not output:
            return None
        try:
            data = json.loads(output)
            entries = data.get("SPDisplaysDataType", [])
            names = [
                entry.get("sppci_model") or entry.get("_name")
                for entry in entries
                if entry.get("sppci_model") or entry.get("_name")
            ]
            return ", ".join(dict.fromkeys(names)) or None
        except (json.JSONDecodeError, AttributeError, TypeError):
            return None
    if sys.platform.startswith("linux"):
        output = _run_command(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            timeout=10.0,
        )
        return output
    return None


def _peak_rss_mb() -> float | None:
    """Return the process high-water mark in MB (macOS reports bytes, Linux KiB)."""
    if resource is None:
        return None
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(raw / (1024**2), 1)
    return round(raw / 1024, 1)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stats(values: list[float]) -> dict[str, float | int | None]:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return {"count": 0, "mean": None, "median": None, "p95": None, "min": None, "max": None, "stdev": None}
    ordered = sorted(clean)
    return {
        "count": len(clean),
        "mean": round(statistics.fmean(ordered), 4),
        "median": round(statistics.median(ordered), 4),
        "p95": round(_percentile(ordered, 95), 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
        "stdev": round(statistics.stdev(ordered), 4) if len(ordered) > 1 else 0.0,
    }


def _percentile(ordered: list[float], pct: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * (pct / 100.0)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _normalize(text: str) -> str:
    return " ".join(str(text).lower().split())


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _git_info() -> dict[str, Any]:
    commit = _run_command(["git", "rev-parse", "HEAD"], timeout=10.0)
    branch = _run_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], timeout=10.0)
    status = _run_command(["git", "status", "--porcelain"], timeout=10.0)
    return {
        "commit": commit,
        "branch": branch,
        "dirty": bool(status),
    }


# ---------------------------------------------------------------------------
# Ollama inspection
# ---------------------------------------------------------------------------


def _ollama_get(base_url: str, path: str, timeout: float = 10.0) -> dict[str, Any]:
    response = httpx.get(f"{base_url.rstrip('/')}{path}", timeout=timeout)
    response.raise_for_status()
    return response.json()


def collect_ollama_info(base_url: str, model_names: list[str]) -> dict[str, Any]:
    info: dict[str, Any] = {"base_url": base_url, "version": None, "models": {}, "errors": []}
    try:
        info["version"] = _ollama_get(base_url, "/api/version").get("version")
    except Exception as exc:  # noqa: BLE001 - report, do not crash environment capture
        info["errors"].append(f"version: {exc}")

    tags: dict[str, Any] = {}
    try:
        payload = _ollama_get(base_url, "/api/tags")
        for model in payload.get("models", []):
            tags[model.get("name", "")] = model
    except Exception as exc:  # noqa: BLE001
        info["errors"].append(f"tags: {exc}")

    for name in model_names:
        entry: dict[str, Any] = {"name": name, "present": False}
        tagged = tags.get(name) or tags.get(f"{name}:latest")
        if tagged:
            entry.update(
                {
                    "present": True,
                    "digest": tagged.get("digest"),
                    "size_bytes": tagged.get("size"),
                    "size_gb": round(tagged.get("size", 0) / (1024**3), 2),
                    "details": tagged.get("details", {}),
                }
            )
        try:
            response = httpx.post(
                f"{base_url.rstrip('/')}/api/show",
                json={"model": name},
                timeout=20.0,
            )
            response.raise_for_status()
            shown = response.json()
            entry["details"] = shown.get("details", entry.get("details", {}))
            entry["capabilities"] = shown.get("capabilities", [])
            model_info = shown.get("model_info", {})
            entry["model_info"] = {
                key: value
                for key, value in model_info.items()
                if any(
                    token in key
                    for token in ("context_length", "embedding_length", "parameter_count", "quantization")
                )
            }
        except Exception as exc:  # noqa: BLE001
            entry["show_error"] = str(exc)
        info["models"][name] = entry
    return info


def ollama_memory_snapshot(base_url: str) -> list[dict[str, Any]]:
    try:
        payload = _ollama_get(base_url, "/api/ps", timeout=10.0)
    except Exception:  # noqa: BLE001 - memory snapshot is best effort
        return []
    snapshot: list[dict[str, Any]] = []
    for model in payload.get("models", []):
        snapshot.append(
            {
                "name": model.get("name"),
                "size_mb": round(model.get("size", 0) / (1024**2), 1),
                "size_vram_mb": round(model.get("size_vram", 0) / (1024**2), 1),
                "expires_at": model.get("expires_at"),
            }
        )
    return snapshot


def _ollama_memory_totals(snapshot: list[dict[str, Any]]) -> dict[str, float | None]:
    if not snapshot:
        return {"model_size_mb": None, "model_vram_mb": None}
    return {
        "model_size_mb": round(sum(item["size_mb"] for item in snapshot), 1),
        "model_vram_mb": round(sum(item["size_vram_mb"] for item in snapshot), 1),
    }


def ollama_process_rss_mb() -> float | None:
    """Sum RSS of Ollama server and llama-server runner processes.

    ``/api/ps`` does not always report every runner (for example, split main and
    assistant models), so process RSS is reported separately as a fuller memory
    signal. It includes shared model pages and is not an exact allocation count.
    """
    output = _run_command(["ps", "-axo", "rss=,command="], timeout=10.0)
    if not output:
        return None
    total_kb = 0
    matched = False
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2:
            continue
        rss, command = parts
        if not rss.isdigit():
            continue
        lowered = command.lower()
        if "llama-server" in lowered or "ollama serve" in lowered or "ollama.app/contents/macos/ollama" in lowered:
            total_kb += int(rss)
            matched = True
    return round(total_kb / 1024, 1) if matched else None


# ---------------------------------------------------------------------------
# Environment and configuration
# ---------------------------------------------------------------------------


def collect_environment() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_brand": _cpu_brand(),
        "cpu_count_logical": None,
        "total_ram_gb": _total_ram_gb(),
        "mac_model": _sysctl("hw.model"),
        "gpu": _gpu_info(),
        "packages": {
            name: _package_version(name)
            for name in ("pymupdf", "lancedb", "pyarrow", "fastapi", "httpx", "pydantic", "uvicorn", "pytest")
        },
    }


def load_questions(path: Path, only: set[str] | None) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions", [])
    if only:
        questions = [q for q in questions if q["id"] in only]
        missing = only - {q["id"] for q in questions}
        if missing:
            raise SystemExit(f"Unknown question id(s): {', '.join(sorted(missing))}")
    payload["questions"] = questions
    return payload


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


def evaluate_response(question: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    """Score one answer against expected content, page and abstention behaviour."""
    answer = str(response.get("answer", ""))
    sufficient = bool(response.get("evidence_sufficient"))
    sources = response.get("sources", []) or []

    cited_pages = sorted({int(source.get("page_number", 0)) for source in sources})
    cited_filenames = sorted({str(source.get("filename", "")) for source in sources})
    expected_pages = [int(page) for page in question.get("expected_pages", [])]
    expected_filename = question.get("_expected_filename")

    checks: dict[str, Any] = {
        "cited_pages": cited_pages,
        "cited_filenames": cited_filenames,
        "expected_pages": expected_pages,
        "source_count": len(sources),
    }

    if question.get("answerable", True):
        expected_any = question.get("expected_any", [])
        content_ok = any(_normalize(candidate) in _normalize(answer) for candidate in expected_any)
        citation_hit = any(page in cited_pages for page in expected_pages)
        filename_ok = bool(expected_filename) and expected_filename in cited_filenames
        unexpected_pages = [page for page in cited_pages if page not in expected_pages]
        citation_precision = (
            round((len(cited_pages) - len(unexpected_pages)) / len(cited_pages), 4)
            if cited_pages
            else 0.0
        )
        passed = content_ok and citation_hit and filename_ok and sufficient
        checks.update(
            {
                "content_ok": content_ok,
                "citation_hit": citation_hit,
                "filename_ok": filename_ok,
                "evidence_sufficient_ok": sufficient,
                "unexpected_pages": unexpected_pages,
                "citation_precision": citation_precision,
            }
        )
    else:
        refusal_ok = _normalize(answer).rstrip(".! ") == "not found in records"
        no_sources = len(sources) == 0
        abstained = not sufficient
        passed = refusal_ok and no_sources and abstained
        checks.update(
            {
                "refusal_ok": refusal_ok,
                "no_sources_ok": no_sources,
                "evidence_sufficient_ok": abstained,
                "citation_precision": None,
            }
        )

    checks["passed"] = passed
    return checks


def _build_report_markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    config = report["configuration"]
    aggregate = report["aggregate"]
    lines: list[str] = []

    lines.append("# Air-Gapped RAG Benchmark Report")
    lines.append("")
    lines.append(f"- **Generated:** {report['generated_at']}")
    lines.append(f"- **Mode:** `{report['mode']}`")
    lines.append(f"- **Corpus version:** `{report['benchmark']['corpus_version']}`")
    lines.append(f"- **Git commit:** `{report['git']['commit']}` (dirty={report['git']['dirty']})")
    lines.append("")
    lines.append("## Environment")
    lines.append("")
    lines.append("| Field | Value |")
    lines.append("|---|---|")
    for label, key in (
        ("Platform", "platform"),
        ("CPU", "cpu_brand"),
        ("GPU", "gpu"),
        ("RAM (GB)", "total_ram_gb"),
        ("Python", "python_version"),
    ):
        lines.append(f"| {label} | {env.get(key)} |")
    lines.append(f"| Ollama | {report['ollama'].get('version')} |")
    for name, model in report["ollama"].get("models", {}).items():
        details = model.get("details", {})
        lines.append(
            f"| Model `{name}` | {details.get('parameter_size')} / "
            f"{details.get('quantization_level')} / digest `{str(model.get('digest'))[:12]}` |"
        )
    lines.append("")
    lines.append("## Configuration")
    lines.append("")
    lines.append("| Setting | Value |")
    lines.append("|---|---|")
    for key, value in config.items():
        lines.append(f"| `{key}` | {value} |")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    quality = aggregate["quality"]
    latency = aggregate["latency"]["overall"]
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Runs | {quality['runs']} |")
    lines.append(f"| Answer accuracy (answerable) | {quality['answer_accuracy']:.1%} |")
    lines.append(f"| Citation hit rate (answerable) | {quality['citation_hit_rate']:.1%} |")
    lines.append(f"| Correct abstention (unanswerable) | {quality['abstention_rate']:.1%} |")
    lines.append(f"| Overall question pass rate | {quality['overall_pass_rate']:.1%} |")
    lines.append(f"| Query latency mean / median / p95 (s) | {latency['mean']} / {latency['median']} / {latency['p95']} |")
    lines.append(f"| Peak client RSS (MB) | {aggregate['memory']['client_process_peak_mb']} |")
    lines.append(f"| Ollama process RSS, peak (MB) | {aggregate['memory']['ollama_process_rss_peak_mb']} |")
    lines.append(f"| Ollama `/api/ps` model size / VRAM (MB) | {aggregate['memory']['ollama_model_size_mb']} / {aggregate['memory']['ollama_model_vram_mb']} |")
    lines.append("")
    lines.append("## Phase timings (seconds, across runs)")
    lines.append("")
    lines.append("| Phase | Mean | Stdev | Min | Max |")
    lines.append("|---|---|---|---|---|")
    for phase, stats in aggregate["phase_timings"].items():
        lines.append(
            f"| {phase} | {stats['mean']} | {stats['stdev']} | {stats['min']} | {stats['max']} |"
        )
    lines.append("")
    lines.append("## Latency by question (seconds)")
    lines.append("")
    lines.append("| ID | Category | Answerable | Mean | Median | Min | Max | Pass rate | Expected pages | Cited pages (first run) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for row in aggregate["by_question"]:
        lines.append(
            f"| {row['id']} | {row['category']} | {row['answerable']} | {row['latency']['mean']} | "
            f"{row['latency']['median']} | {row['latency']['min']} | {row['latency']['max']} | "
            f"{row['pass_rate']:.0%} | {row['expected_pages']} | {row['cited_pages_first_run']} |"
        )
    lines.append("")
    lines.append("## Per-run detail")
    lines.append("")
    for run in report["runs"]:
        summary = run["summary"]
        lines.append(
            f"### Run {run['run']} — {summary['passed']}/{summary['total']} questions passed "
            f"({summary['elapsed_s']} s)"
        )
        lines.append("")
        lines.append("| Question | Latency (s) | Answer | Sufficient | Cited pages | Result |")
        lines.append("|---|---|---|---|---|---|")
        for item in run["questions"]:
            answer = item["answer"].replace("|", "\\|")
            if len(answer) > 90:
                answer = answer[:87] + "..."
            lines.append(
                f"| {item['id']} | {item['latency_s']} | {answer} | {item['evidence_sufficient']} | "
                f"{item['checks']['cited_pages']} | {'PASS' if item['passed'] else 'FAIL'} |"
            )
        lines.append("")
    lines.append("## Limitations")
    lines.append("")
    for limitation in report["limitations"]:
        lines.append(f"- {limitation}")
    lines.append("")
    lines.append("## Reproduction")
    lines.append("")
    lines.append("```bash")
    lines.append(report["reproduction_command"])
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# In-process runner
# ---------------------------------------------------------------------------


def _load_backend() -> dict[str, Any]:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.core.config import Settings, get_settings  # noqa: PLC0415
    from app.main import app  # noqa: PLC0415

    return {
        "app": app,
        "Settings": Settings,
        "get_settings": get_settings,
    }


def _run_in_process(
    args: argparse.Namespace,
    questions: list[dict[str, Any]],
    document: dict[str, Any],
    corpus_bytes: bytes,
) -> tuple[dict[str, Any], str]:
    backend = _load_backend()
    from fastapi.testclient import TestClient  # noqa: PLC0415

    app = backend["app"]
    run_dir = Path(tempfile.mkdtemp(prefix="air-gapped-rag-bench-", dir=args.temp_root))
    upload_dir = run_dir / "uploads"
    lancedb_dir = run_dir / "lancedb"
    upload_dir.mkdir(parents=True, exist_ok=True)
    lancedb_dir.mkdir(parents=True, exist_ok=True)

    settings = backend["Settings"](
        upload_dir=upload_dir,
        lancedb_dir=lancedb_dir,
        ollama_base_url=args.ollama_url,
        embedding_model=args.embedding_model,
        llm_model=args.llm_model,
        llm_num_predict=args.num_predict,
    )
    app.dependency_overrides[backend["get_settings"]] = lambda: settings

    run: dict[str, Any] = {
        "phases": {},
        "memory": {},
        "document": {
            "filename": document["filename"],
            "expected_pages": document["pages"],
            "sha256": _sha256(corpus_bytes),
            "size_bytes": len(corpus_bytes),
        },
        "questions": [],
        "ollama_ps": {},
    }
    started = time.perf_counter()

    try:
        client = TestClient(app)
        # Starlette's TestClient does not expose httpx's timeout argument.
        client.timeout = httpx.Timeout(args.request_timeout)
        with client:
            run["memory"]["client_process_peak_mb_before"] = _peak_rss_mb()

            run["phases"]["corpus_generation_s"] = 0.0  # generated once before runs

            t0 = time.perf_counter()
            upload = client.post(
                "/api/v1/documents/upload",
                files={"file": (document["filename"], corpus_bytes, "application/pdf")},
            )
            run["phases"]["upload_extract_s"] = round(time.perf_counter() - t0, 4)
            if upload.status_code != 201:
                raise RuntimeError(f"Upload failed ({upload.status_code}): {upload.text}")
            upload_payload = upload.json()
            document_id = upload_payload["document_id"]
            run["document"].update(
                {
                    "document_id": document_id,
                    "total_pages": upload_payload["total_pages"],
                    "page_word_counts": [page["word_count"] for page in upload_payload["pages"]],
                    "ocr_pages": [page["page_number"] for page in upload_payload["pages"] if page.get("ocr_applied")],
                }
            )
            run["memory"]["client_process_peak_mb_after_upload"] = _peak_rss_mb()

            t0 = time.perf_counter()
            index = client.post(f"/api/v1/documents/{document_id}/index?reindex=true")
            run["phases"]["index_s"] = round(time.perf_counter() - t0, 4)
            if index.status_code != 200:
                raise RuntimeError(f"Indexing failed ({index.status_code}): {index.text}")
            run["document"]["total_chunks"] = index.json()["total_chunks"]
            run["memory"]["client_process_peak_mb_after_index"] = _peak_rss_mb()

            # Warm up the model once per run; excluded from measured latency.
            warmup_question = next((q for q in questions if q.get("answerable", True)), None)
            if args.warmup and warmup_question:
                t0 = time.perf_counter()
                warmup = client.post(
                    "/api/v1/answer",
                    json={
                        "query": warmup_question["query"],
                        "document_id": document_id,
                        "limit": args.limit,
                    },
                )
                run["phases"]["warmup_s"] = round(time.perf_counter() - t0, 4)
                run["warmup_status"] = warmup.status_code
            else:
                run["phases"]["warmup_s"] = 0.0
                run["warmup_status"] = None

            run["ollama_ps"]["after_warmup"] = ollama_memory_snapshot(args.ollama_url)
            run["memory"]["ollama_process_rss_mb_after_warmup"] = ollama_process_rss_mb()
            run["memory"]["client_process_peak_mb_after_warmup"] = _peak_rss_mb()

            evaluation_started = time.perf_counter()
            for question in questions:
                t0 = time.perf_counter()
                response = client.post(
                    "/api/v1/answer",
                    json={
                        "query": question["query"],
                        "document_id": document_id,
                        "limit": args.limit,
                    },
                )
                latency = time.perf_counter() - t0
                item: dict[str, Any] = {
                    "id": question["id"],
                    "category": question["category"],
                    "answerable": question.get("answerable", True),
                    "query": question["query"],
                    "latency_s": round(latency, 4),
                    "http_status": response.status_code,
                }
                if response.status_code != 200:
                    item.update(
                        {
                            "answer": f"HTTP {response.status_code}",
                            "evidence_sufficient": False,
                            "sources": [],
                            "error": response.text[:500],
                            "checks": {"passed": False, "cited_pages": []},
                            "passed": False,
                        }
                    )
                else:
                    payload = response.json()
                    item.update(
                        {
                            "answer": payload.get("answer", ""),
                            "evidence_sufficient": payload.get("evidence_sufficient"),
                            "sources": [
                                {
                                    "chunk_id": source.get("chunk_id"),
                                    "document_id": source.get("document_id"),
                                    "filename": source.get("filename"),
                                    "page_number": source.get("page_number"),
                                }
                                for source in payload.get("sources", [])
                            ],
                            "server_elapsed_s": payload.get("elapsed_seconds"),
                            "model": payload.get("model"),
                        }
                    )
                    item["checks"] = evaluate_response(question, payload)
                    item["passed"] = bool(item["checks"]["passed"])
                run["questions"].append(item)
            run["phases"]["evaluation_s"] = round(time.perf_counter() - evaluation_started, 4)

            run["ollama_ps"]["after_evaluation"] = ollama_memory_snapshot(args.ollama_url)
            run["memory"]["ollama_process_rss_mb_after_evaluation"] = ollama_process_rss_mb()
            run["memory"]["client_process_peak_mb_after_evaluation"] = _peak_rss_mb()
    finally:
        app.dependency_overrides.pop(backend["get_settings"], None)
        run["phases"]["elapsed_s"] = round(time.perf_counter() - started, 4)
        if not args.keep_workdir:
            shutil.rmtree(run_dir, ignore_errors=True)
        else:
            run["workdir"] = str(run_dir)

    passed = sum(1 for item in run["questions"] if item["passed"])
    run["summary"] = {
        "total": len(run["questions"]),
        "passed": passed,
        "failed": len(run["questions"]) - passed,
        "elapsed_s": run["phases"]["elapsed_s"],
    }
    run["memory"]["client_process_peak_mb"] = _peak_rss_mb()
    memory = _ollama_memory_totals(run["ollama_ps"].get("after_evaluation") or [])
    run["memory"].update(memory)
    return run, document_id


def _run_live(
    args: argparse.Namespace,
    questions: list[dict[str, Any]],
    document: dict[str, Any],
    corpus_bytes: bytes,
) -> tuple[dict[str, Any], str]:
    run: dict[str, Any] = {
        "phases": {},
        "memory": {},
        "document": {
            "filename": document["filename"],
            "expected_pages": document["pages"],
            "sha256": _sha256(corpus_bytes),
            "size_bytes": len(corpus_bytes),
        },
        "questions": [],
        "ollama_ps": {},
    }
    started = time.perf_counter()

    with httpx.Client(base_url=args.url.rstrip("/"), timeout=args.request_timeout) as client:
        health = client.get("/health")
        health.raise_for_status()
        run["health"] = health.json()

        t0 = time.perf_counter()
        upload = client.post(
            "/api/v1/documents/upload",
            files={"file": (document["filename"], corpus_bytes, "application/pdf")},
        )
        run["phases"]["upload_extract_s"] = round(time.perf_counter() - t0, 4)
        if upload.status_code != 201:
            raise RuntimeError(f"Upload failed ({upload.status_code}): {upload.text}")
        upload_payload = upload.json()
        document_id = upload_payload["document_id"]
        run["document"].update(
            {
                "document_id": document_id,
                "total_pages": upload_payload["total_pages"],
                "page_word_counts": [page["word_count"] for page in upload_payload["pages"]],
                "ocr_pages": [page["page_number"] for page in upload_payload["pages"] if page.get("ocr_applied")],
            }
        )

        t0 = time.perf_counter()
        index = client.post(f"/api/v1/documents/{document_id}/index?reindex=true")
        run["phases"]["index_s"] = round(time.perf_counter() - t0, 4)
        if index.status_code != 200:
            raise RuntimeError(f"Indexing failed ({index.status_code}): {index.text}")
        run["document"]["total_chunks"] = index.json()["total_chunks"]

        warmup_question = next((q for q in questions if q.get("answerable", True)), None)
        if args.warmup and warmup_question:
            t0 = time.perf_counter()
            warmup = client.post(
                "/api/v1/answer",
                json={"query": warmup_question["query"], "document_id": document_id, "limit": args.limit},
            )
            run["phases"]["warmup_s"] = round(time.perf_counter() - t0, 4)
            run["warmup_status"] = warmup.status_code
        else:
            run["phases"]["warmup_s"] = 0.0
            run["warmup_status"] = None

        run["ollama_ps"]["after_warmup"] = ollama_memory_snapshot(args.ollama_url)
        run["memory"]["ollama_process_rss_mb_after_warmup"] = ollama_process_rss_mb()

        evaluation_started = time.perf_counter()
        for question in questions:
            t0 = time.perf_counter()
            response = client.post(
                "/api/v1/answer",
                json={"query": question["query"], "document_id": document_id, "limit": args.limit},
            )
            latency = time.perf_counter() - t0
            item: dict[str, Any] = {
                "id": question["id"],
                "category": question["category"],
                "answerable": question.get("answerable", True),
                "query": question["query"],
                "latency_s": round(latency, 4),
                "http_status": response.status_code,
            }
            if response.status_code != 200:
                item.update(
                    {
                        "answer": f"HTTP {response.status_code}",
                        "evidence_sufficient": False,
                        "sources": [],
                        "error": response.text[:500],
                        "checks": {"passed": False, "cited_pages": []},
                        "passed": False,
                    }
                )
            else:
                payload = response.json()
                item.update(
                    {
                        "answer": payload.get("answer", ""),
                        "evidence_sufficient": payload.get("evidence_sufficient"),
                        "sources": [
                            {
                                "chunk_id": source.get("chunk_id"),
                                "document_id": source.get("document_id"),
                                "filename": source.get("filename"),
                                "page_number": source.get("page_number"),
                            }
                            for source in payload.get("sources", [])
                        ],
                        "server_elapsed_s": payload.get("elapsed_seconds"),
                        "model": payload.get("model"),
                    }
                )
                item["checks"] = evaluate_response(question, payload)
                item["passed"] = bool(item["checks"]["passed"])
            run["questions"].append(item)
        run["phases"]["evaluation_s"] = round(time.perf_counter() - evaluation_started, 4)

        run["ollama_ps"]["after_evaluation"] = ollama_memory_snapshot(args.ollama_url)
        run["memory"]["ollama_process_rss_mb_after_evaluation"] = ollama_process_rss_mb()

    passed = sum(1 for item in run["questions"] if item["passed"])
    run["phases"]["elapsed_s"] = round(time.perf_counter() - started, 4)
    run["summary"] = {
        "total": len(run["questions"]),
        "passed": passed,
        "failed": len(run["questions"]) - passed,
        "elapsed_s": run["phases"]["elapsed_s"],
    }
    run["memory"]["client_process_peak_mb"] = _peak_rss_mb()
    run["memory"].update(_ollama_memory_totals(run["ollama_ps"].get("after_evaluation") or []))
    return run, document_id


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def aggregate_runs(
    runs: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    phase_names: list[str],
) -> dict[str, Any]:
    all_latencies = [item["latency_s"] for run in runs for item in run["questions"]]
    answerable = [item for run in runs for item in run["questions"] if item["answerable"]]
    unanswerable = [item for run in runs for item in run["questions"] if not item["answerable"]]

    by_question: list[dict[str, Any]] = []
    for question in questions:
        items = [item for run in runs for item in run["questions"] if item["id"] == question["id"]]
        latencies = [item["latency_s"] for item in items]
        first_run_item = runs[0]["questions"][[i["id"] for i in runs[0]["questions"]].index(question["id"])] if runs else {}
        by_question.append(
            {
                "id": question["id"],
                "category": question["category"],
                "answerable": question.get("answerable", True),
                "query": question["query"],
                "latency": _stats(latencies),
                "pass_rate": round(sum(1 for item in items if item["passed"]) / len(items), 4) if items else 0.0,
                "expected_pages": question.get("expected_pages", []),
                "cited_pages_first_run": first_run_item.get("checks", {}).get("cited_pages", []),
                "answers": [item["answer"] for item in items],
            }
        )

    phase_timings = {
        phase: _stats([run["phases"].get(phase) for run in runs])  # type: ignore[list-item]
        for phase in phase_names
    }

    def _rate(items: list[dict[str, Any]], predicate) -> float:  # noqa: ANN001
        return round(sum(1 for item in items if predicate(item)) / len(items), 4) if items else 0.0

    quality = {
        "runs": len(runs),
        "answerable_total": len(answerable),
        "answerable_passed": sum(1 for item in answerable if item["passed"]),
        "answer_accuracy": _rate(answerable, lambda item: item["checks"].get("content_ok")),
        "citation_hit_rate": _rate(answerable, lambda item: item["checks"].get("citation_hit")),
        "abstention_total": len(unanswerable),
        "abstention_passed": sum(1 for item in unanswerable if item["passed"]),
        "abstention_rate": _rate(unanswerable, lambda item: item["passed"]),
        "overall_pass_rate": round(
            sum(1 for run in runs for item in run["questions"] if item["passed"])
            / max(1, sum(len(run["questions"]) for run in runs)),
            4,
        ),
    }

    client_peaks = [run["memory"].get("client_process_peak_mb") for run in runs]
    model_sizes = [run["memory"].get("model_size_mb") for run in runs]
    model_vrams = [run["memory"].get("model_vram_mb") for run in runs]
    process_rss = [run["memory"].get("ollama_process_rss_mb_after_evaluation") for run in runs]
    memory = {
        "client_process_peak_mb": max((value for value in client_peaks if value is not None), default=None),
        "ollama_model_size_mb": max((value for value in model_sizes if value is not None), default=None),
        "ollama_model_vram_mb": max((value for value in model_vrams if value is not None), default=None),
        "ollama_process_rss_peak_mb": max((value for value in process_rss if value is not None), default=None),
        "per_run_client_peak_mb": client_peaks,
    }

    return {
        "latency": {"overall": _stats(all_latencies), "by_run": [_stats([item["latency_s"] for item in run["questions"]]) for run in runs]},
        "by_question": by_question,
        "phase_timings": phase_timings,
        "quality": quality,
        "memory": memory,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Air-Gapped RAG benchmark.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--local", action="store_true", help="Run in-process with FastAPI TestClient (default)")
    parser.add_argument("--url", default=None, help="Evaluate a running backend at this base URL instead")
    parser.add_argument("--runs", type=int, default=3, help="Number of repeated evaluation runs")
    parser.add_argument("--warmup", type=int, default=1, help="Warm-up queries per run (excluded from latency)")
    parser.add_argument("--limit", type=int, default=4, help="Top-k chunks retrieved per question")
    parser.add_argument("--only", default=None, help="Comma-separated question IDs to run")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for JSON and Markdown reports")
    parser.add_argument("--label", default="local", help="Label prefix for report filenames")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434", help="Local Ollama base URL")
    parser.add_argument("--embedding-model", default="nomic-embed-text", help="Ollama embedding model")
    parser.add_argument("--llm-model", default="gemma4:12b", help="Ollama generation model")
    parser.add_argument("--num-predict", type=int, default=1024, help="Ollama num_predict option")
    parser.add_argument("--request-timeout", type=float, default=300.0, help="HTTP timeout for benchmark requests (seconds)")
    parser.add_argument("--temp-root", default=None, help="Parent directory for per-run temporary storage")
    parser.add_argument("--keep-workdir", action="store_true", help="Keep per-run upload and LanceDB directories")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.runs < 1:
        raise SystemExit("--runs must be at least 1")
    if args.url:
        args.local = False
    else:
        args.local = True

    only = {item.strip() for item in args.only.split(",")} if args.only else None
    payload = load_questions(QUESTIONS_PATH, only)
    questions = payload["questions"]
    if not questions:
        raise SystemExit("No questions selected.")

    if args.local and str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from benchmarks.corpus import (  # noqa: PLC0415
        BENCHMARK_CORPUS_VERSION,
        generate_benchmark_contract_pdf,
    )

    document = payload["documents"]["msa"]
    corpus_started = time.perf_counter()
    corpus_bytes = generate_benchmark_contract_pdf()
    corpus_generation_s = round(time.perf_counter() - corpus_started, 4)
    expected_filename = document["filename"]
    for question in questions:
        question["_expected_filename"] = expected_filename

    # Pre-flight: Ollama must be reachable and the configured models must exist.
    print(f"[*] Checking local Ollama at {args.ollama_url} ...")
    ollama_info = collect_ollama_info(args.ollama_url, [args.embedding_model, args.llm_model])
    missing = [name for name, info in ollama_info["models"].items() if not info.get("present")]
    if ollama_info["errors"] and ollama_info["version"] is None:
        raise SystemExit(
            f"Cannot reach Ollama at {args.ollama_url}. Start it with 'ollama serve'.\n"
            f"Details: {'; '.join(ollama_info['errors'])}"
        )
    if missing:
        pulls = " && ".join(f"ollama pull {name}" for name in missing)
        raise SystemExit(f"Missing local model(s): {', '.join(missing)}. Run: {pulls}")

    environment = collect_environment()
    environment["cpu_count_logical"] = os.cpu_count()
    git_info = _git_info()

    configuration = {
        "embedding_model": args.embedding_model,
        "llm_model": args.llm_model,
        "llm_temperature": 0.0,
        "llm_num_predict": args.num_predict,
        "retrieval_limit": args.limit,
        "chunk_target_words": 400,
        "chunk_overlap_words": 50,
        "embedding_dim": 768,
        "runs": args.runs,
        "warmup_queries_per_run": args.warmup,
        "questions": len(questions),
    }

    print(
        f"[*] Corpus: {document['filename']} ({document['pages']} pages, "
        f"{len(corpus_bytes)} bytes, sha256={_sha256(corpus_bytes)[:12]}...)"
    )
    print(f"[*] Mode: {'in-process' if args.local else args.url} | runs={args.runs} | questions={len(questions)}")

    runs: list[dict[str, Any]] = []
    for run_index in range(1, args.runs + 1):
        print(f"\n=== Run {run_index}/{args.runs} ===")
        if args.local:
            run, _ = _run_in_process(args, questions, document, corpus_bytes)
        else:
            run, _ = _run_live(args, questions, document, corpus_bytes)
        run["run"] = run_index
        runs.append(run)
        print(
            f"    passed {run['summary']['passed']}/{run['summary']['total']} questions in "
            f"{run['summary']['elapsed_s']:.1f}s | upload {run['phases']['upload_extract_s']:.2f}s | "
            f"index {run['phases']['index_s']:.2f}s | eval {run['phases']['evaluation_s']:.1f}s"
        )

    phase_names = ["corpus_generation_s", "upload_extract_s", "index_s", "warmup_s", "evaluation_s", "elapsed_s"]
    aggregate = aggregate_runs(runs, questions, phase_names)

    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "benchmark": {
            "name": "Air-Gapped RAG local performance and quality benchmark",
            "corpus_version": BENCHMARK_CORPUS_VERSION,
            "questions_file": str(QUESTIONS_PATH.relative_to(REPO_ROOT)),
            "questions_count": len(questions),
            "document": document,
            "corpus_generation_s": corpus_generation_s,
        },
        "generated_at": _utc_timestamp(),
        "mode": "in-process" if args.local else f"live:{args.url}",
        "git": git_info,
        "environment": environment,
        "ollama": ollama_info,
        "configuration": configuration,
        "runs": runs,
        "aggregate": aggregate,
        "limitations": [
            "Single synthetic 6-page contract; results do not generalize to large or heterogeneous corpora.",
            "Single machine, OS, model family and quantization (see Environment); latency and memory are hardware-specific.",
            "Ollama runs out of process. Client RSS excludes model weights; Ollama model memory is reported separately from /api/ps and is not total system memory.",
            "On macOS, idle system sleep suspends the benchmark process and inflates wall-clock timings. Run under 'caffeinate -dimsu' (or disable idle sleep) for valid results.",
            "/api/ps can omit split runner memory (for example, a separate main and assistant model). Ollama process RSS sums llama-server/Ollama processes and includes shared model pages, so it is a fuller but not exact allocation measure.",
            "Latency is end-to-end in-process HTTP (query embedding, retrieval, generation); it excludes frontend rendering and any concurrent load.",
            "Questions run sequentially with a fixed order after one warm-up query per run; no concurrency or sustained-load behaviour is measured.",
            "The corpus is digitally generated text, so the OCR path and scanned-document performance are not measured.",
            "Peak memory is the process high-water mark, not an instantaneous or per-phase allocation profile.",
            "LLM output can vary slightly across runs even at temperature 0 because of backend and hardware nondeterminism.",
            "Only one document is indexed per run; multi-document retrieval and index scaling are not measured.",
        ],
        "reproduction_command": (
            "backend/.venv/bin/python benchmarks/run_benchmark.py --local "
            f"--runs {args.runs} --warmup {args.warmup} --limit {args.limit}"
        ),
    }

    args.output.mkdir(parents=True, exist_ok=True)
    stem = f"{args.label}-{_file_timestamp()}"
    json_path = args.output / f"{stem}.json"
    markdown_path = args.output / f"{stem}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(_build_report_markdown(report) + "\n", encoding="utf-8")

    print("\n=== Aggregate ===")
    quality = aggregate["quality"]
    latency = aggregate["latency"]["overall"]
    print(
        f"Answer accuracy: {quality['answer_accuracy']:.1%} | "
        f"citation hit rate: {quality['citation_hit_rate']:.1%} | "
        f"abstention: {quality['abstention_rate']:.1%} | "
        f"overall pass: {quality['overall_pass_rate']:.1%}"
    )
    print(
        f"Latency mean/median/p95: {latency['mean']}s / {latency['median']}s / {latency['p95']}s | "
        f"client peak RSS: {aggregate['memory']['client_process_peak_mb']} MB | "
        f"Ollama process RSS: {aggregate['memory']['ollama_process_rss_peak_mb']} MB"
    )
    print(f"\n[*] JSON report:     {json_path}")
    print(f"[*] Markdown report: {markdown_path}")

    failures = [item for run in runs for item in run["questions"] if not item["passed"]]
    if failures:
        print(f"\n[!] {len(failures)} question evaluation(s) failed. See the report for details.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
