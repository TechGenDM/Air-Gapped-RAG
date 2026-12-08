"""Validate the reproducible benchmark corpus and its predefined questions.

These tests are deliberately fast and run without Ollama: they guard the
benchmark's inputs (deterministic PDF bytes, page counts, expected evidence and
absent terms) so recorded results cannot silently drift from the corpus.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.corpus import (  # noqa: E402
    BENCHMARK_CORPUS_VERSION,
    BENCHMARK_DOCUMENT_FILENAME,
    BENCHMARK_DOCUMENT_PAGES,
    generate_benchmark_contract_pdf,
    generate_demo_contract_pdf,
)
from app.services.pdf_service import extract_pdf_pages  # noqa: E402

QUESTIONS_PATH = REPO_ROOT / "benchmarks" / "questions.json"


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


@pytest.fixture(scope="module")
def benchmark_pdf() -> bytes:
    return generate_benchmark_contract_pdf()


@pytest.fixture(scope="module")
def benchmark_pages(benchmark_pdf: bytes):
    return extract_pdf_pages(benchmark_pdf)


@pytest.fixture(scope="module")
def questions_payload() -> dict:
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def test_benchmark_corpus_is_deterministic():
    """The same code must produce byte-identical PDFs on repeated generation."""
    first = generate_benchmark_contract_pdf()
    second = generate_benchmark_contract_pdf()
    assert first == second
    assert first.startswith(b"%PDF-")


def test_benchmark_corpus_page_structure(benchmark_pages):
    """The benchmark contract must keep its documented physical page layout."""
    assert benchmark_pages.total_pages == BENCHMARK_DOCUMENT_PAGES
    assert [page.page_number for page in benchmark_pages.pages] == list(
        range(1, BENCHMARK_DOCUMENT_PAGES + 1)
    )
    for page in benchmark_pages.pages:
        assert page.text.strip(), f"Page {page.page_number} is unexpectedly empty"
        assert page.ocr_applied is False, "Benchmark corpus should use digital text, not OCR"
        assert page.word_count > 20


def test_questions_file_matches_corpus(questions_payload):
    """Question metadata must stay in sync with the generated corpus."""
    assert questions_payload["corpus_version"] == BENCHMARK_CORPUS_VERSION

    document = questions_payload["documents"]["msa"]
    assert document["filename"] == BENCHMARK_DOCUMENT_FILENAME
    assert document["pages"] == BENCHMARK_DOCUMENT_PAGES

    ids = [question["id"] for question in questions_payload["questions"]]
    assert len(ids) == len(set(ids)), "Question IDs must be unique"
    assert len(ids) >= 10

    for question in questions_payload["questions"]:
        assert question["document"] == "msa"
        assert question["query"].strip()
        assert isinstance(question["answerable"], bool)
        if question["answerable"]:
            assert question["expected_any"], f"{question['id']} has no expected answer text"
            assert question["expected_pages"], f"{question['id']} has no expected page"
            for page in question["expected_pages"]:
                assert 1 <= page <= BENCHMARK_DOCUMENT_PAGES
        else:
            assert question.get("absent_terms"), f"{question['id']} has no absent terms"


def test_answerable_questions_have_evidence_on_expected_pages(benchmark_pages, questions_payload):
    """Every expected answer must actually appear on the cited physical page."""
    pages = {page.page_number: _normalize(page.text) for page in benchmark_pages.pages}

    for question in questions_payload["questions"]:
        if not question["answerable"]:
            continue
        expected_any = [_normalize(value) for value in question["expected_any"]]
        assert any(
            candidate in pages[page]
            for page in question["expected_pages"]
            for candidate in expected_any
        ), f"{question['id']} expected evidence is missing from pages {question['expected_pages']}"


def test_unanswerable_questions_are_absent_from_corpus(benchmark_pages, questions_payload):
    """Unanswerable questions must target terms that do not exist anywhere in the corpus."""
    corpus_text = _normalize(" ".join(page.text for page in benchmark_pages.pages))

    for question in questions_payload["questions"]:
        if question["answerable"]:
            continue
        for term in question["absent_terms"]:
            assert _normalize(term) not in corpus_text, (
                f"{question['id']} expects '{term}' to be absent, but it appears in the corpus"
            )


def test_demo_contract_corpus_is_unchanged():
    """The demo corpus was moved to benchmarks/corpus.py; its values must be preserved."""
    pages = extract_pdf_pages(generate_demo_contract_pdf())
    assert pages.total_pages == 3
    combined = _normalize(" ".join(page.text for page in pages.pages))
    assert "msa-2026-synth-001" in combined
    assert "$250,000" in combined
    assert "delaware" in combined
    assert "three (3) years" in combined
