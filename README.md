# Air-Gapped RAG

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python: 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16.4-black.svg)](https://nextjs.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-4.0-38B2AC.svg)](https://tailwindcss.com/)
[![Vector DB: LanceDB](https://img.shields.io/badge/LanceDB-Embedded-orange.svg)](https://lancedb.github.io/lancedb/)
[![Local-First](https://img.shields.io/badge/Local--First-Prototype-blue.svg)](#offline-check-network-isolation-pending)

**Ask questions about your PDF contracts and get answers that point to the exact page, all on your own computer.**

You upload a PDF, the app reads it (even scanned pages), and then you ask questions in plain English, such as *"What is the payment schedule?"*. Every answer shows the page numbers it came from, so you can check it yourself. If the answer is not in the document, the app says **"Not found in records"** instead of guessing.

Nothing is sent to the internet. The AI models run on your own machine, so private documents stay private.

Built for the **Hacktoberfest 2026 Week 2 Open-Source AI Challenge**.

---

## Contents

- [Quick start (about 15 minutes)](#quick-start-about-15-minutes)
- [How to use the app](#how-to-use-the-app)
- [Stopping and starting again](#stopping-and-starting-again)
- [If something goes wrong](#if-something-goes-wrong)
- [For developers](#for-developers)

---

## Quick start (about 15 minutes)

These steps are for **macOS**. Linux works too (see the notes in step 1). On Windows, use [WSL](https://learn.microsoft.com/windows/wsl/install) and follow the Linux notes.

**What your computer needs:** about **10 GB of free disk space** (mostly for the AI model) and ideally **16 GB of memory (RAM) or more**. The first setup also needs an internet connection to download everything. After that, the app works offline.

All commands below are typed into the **Terminal** app. On a Mac, press `Cmd + Space`, type `Terminal`, and press Enter. Paste a command, press Enter, and wait for it to finish before typing the next one.

### Step 1: Install the tools (one time only)

The app needs five free tools:

| Tool | What it does for this app |
|---|---|
| **Homebrew** | Installs the other tools on a Mac |
| **uv** | Runs the Python part of the app (the backend) and installs Python for you |
| **Node.js + pnpm** | Run the website part of the app (the frontend) |
| **Ollama** | Runs the AI models on your computer |
| **Tesseract** | Reads text from scanned PDFs (pictures of pages) |

1. **Install Homebrew** (skip this if you already have it). Paste this command and follow what it prints:

   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. **Install the other tools** with one command:

   ```bash
   brew install git uv node pnpm ollama tesseract
   ```

> **On Linux:** install `git`, `node` (version 20 or newer), `tesseract-ocr` and `curl` with your package manager, then:
> `curl -LsSf https://astral.sh/uv/install.sh | sh`, `npm install -g pnpm`, and `curl -fsSL https://ollama.com/install.sh | sh`.

### Step 2: Download the app (one time only)

```bash
git clone https://github.com/TechGenDM/Air-Gapped-RAG.git
```

```bash
cd Air-Gapped-RAG
```

### Step 3: Start the app

The first time, run it with `--pull` so it also downloads the two AI models (about 8 GB, so this can take a while):

```bash
./start.sh --pull
```

Every time after that, just run:

```bash
./start.sh
```

This one command does everything for you. It checks your tools, starts Ollama, checks the AI models, installs what the app needs, and starts both parts of the app. When it's ready, you'll see:

```text
Air-Gapped RAG is running.
  App:       http://localhost:3000
```

### Step 4: Open the app

Open **[http://localhost:3000](http://localhost:3000)** in your web browser. Keep the Terminal window open while you use the app.

---

## How to use the app

1. **Upload a PDF.** Drag a PDF onto the page, or click **Click to select a file**. The limit is 50 MB. The app shows the text it found on every page. Scanned pages are marked **OCR Extracted**.
2. **Index it.** Click **Index Document for Q&A**. This takes a few seconds. When it's done, you'll see **Ready for Q&A**.
3. **Ask a question.** Type a question, such as *"What are the payment terms?"*, and click **Ask Question**. You can also click one of the suggestions.
4. **Check the answer.** Each answer can take **15 to 60 seconds**, because the AI is running on your own computer. Under the answer, **Verified Source Citations** shows the page or pages it came from.
5. **"Not found in records"** means the document doesn't contain the answer. The app is built to say this instead of making something up.

To work with a different file, click **Upload Another PDF**.

---

## Stopping and starting again

- **To stop the app:** click the Terminal window and press `Ctrl + C`. Everything the script started is shut down.
- **To start it again later:** open Terminal and run:

  ```bash
  cd Air-Gapped-RAG
  ```

  ```bash
  ./start.sh
  ```

  If you downloaded the app somewhere other than your home folder, `cd` into that folder instead.

- **To get the latest version:** stop the app, run `git pull` in the `Air-Gapped-RAG` folder, then run `./start.sh` again.

Useful options:

| Command | What it does |
|---|---|
| `./start.sh` | Normal start |
| `./start.sh --pull` | Also downloads any missing AI models |
| `./start.sh --skip-install` | Starts faster by skipping the dependency check |
| `./start.sh --help` | Shows all options |

---

## If something goes wrong

The script stops with a clear message when something is missing. Common ones:

| You see | What to do |
|---|---|
| `uv is not installed` (or `pnpm`, `node`, `ollama`) | Run step 1 again: `brew install git uv node pnpm ollama tesseract` |
| `Ollama model '...' is not pulled` | Run `./start.sh --pull` to download it |
| `Port 8000 is already in use` (or `3000`) | The app, or another program, is already running. Close the other Terminal window that runs it, or restart your computer. |
| `permission denied: ./start.sh` | Run `chmod +x start.sh` once, then try again |
| `tesseract not found` warning | Scanned PDFs won't be readable. Run `brew install tesseract` |
| An answer seems stuck | Wait up to a minute. Answers are slow on the first question while the model loads. |
| The top-right badge says **Offline (Port 8000)** | Make sure the Terminal window running `./start.sh` is still open and shows no errors |

Still stuck? [Open an issue](https://github.com/TechGenDM/Air-Gapped-RAG/issues) and paste what the Terminal shows.

---

## For developers

Everything below is technical detail for people who want to change, test, or verify the app.

### Why this exists

Organizations reviewing confidential commercial agreements and contracts cannot use cloud-hosted AI APIs (OpenAI, Anthropic, Google Cloud) without risking exposure of private terms, pricing schedules, or customer NDAs. Standard RAG frameworks also have failure modes that matter in legal work:

1. **Unverifiable citations:** most vector pipelines chunk text across pages and lose the original page references.
2. **Scanned PDF blindness:** pure digital parsers silently return empty text for scanned or image-based pages.
3. **Hallucination under uncertainty:** LLMs tend to invent plausible answers when evidence is missing.
4. **Cloud leaks and telemetry:** many tools phone home for analytics, hosted fonts, or API telemetry.

Air-Gapped RAG combines offline document extraction (PyMuPDF + Tesseract OCR), page-preserving chunking, an embedded vector index (LanceDB), and local open-weights LLM inference (Ollama + Gemma 4 12B) in a Next.js + FastAPI web app.

### Architecture

```mermaid
flowchart TD
    subgraph Client["Frontend (Next.js 16 + React 19 + Tailwind CSS 4)"]
        UI[Interactive RAG Dashboard]
        UploadZone[Drag-and-Drop PDF Upload]
        DocView[Document & Page Inspector]
        QAPanel[Evidence-Backed Q&A Panel]
    end

    subgraph Backend["FastAPI Backend (Python 3.12)"]
        API[API Router /api/v1]
        Storage[Local File Storage /data/uploads]
        PDFService[PyMuPDF Text & Tesseract OCR Service]
        Chunker[Page-Aware Sliding Window Chunker]
        EmbedService[Local Embedding Client]
        LanceDB[(LanceDB Embedded Vector Table)]
        LLMService[Local Ollama LLM Client]
    end

    subgraph LocalEngine["Local AI Infrastructure (Ollama)"]
        EmbedModel["nomic-embed-text (Embeddings)"]
        GenModel["gemma4:12b (Local LLM Inference)"]
    end

    UploadZone -->|1. Multipart PDF Upload| API
    API -->|Save with UUID| Storage
    API -->|Extract Text & OCR Fallback| PDFService
    PDFService -->|Preserve 1-Indexed Pages| Chunker
    Chunker -->|Dense Vector Request| EmbedService
    EmbedService -->|Local Vectorization via /api/embed| EmbedModel
    EmbedService -->|Store Chunks & Embeddings| LanceDB

    QAPanel -->|2. Natural Language Query| API
    API -->|Vector Similarity Search| LanceDB
    LanceDB -->|Top K Scored Chunks| LLMService
    LLMService -->|Strict Grounding Context| GenModel
    GenModel -->|Answer with Citations| LLMService
    LLMService -->|Validate Citations Against Chunks| API
    API -->|3. Answer + Verified Page Citations| QAPanel
```

### Core features

- **Local-first (network isolation verification pending):** embeddings (`nomic-embed-text`) and generation (`gemma4:12b`) run over loopback (`127.0.0.1`), with no cloud LLM API calls, hosted fonts, or remote analytics configured. Full physical air-gap isolation and zero network egress have not yet been independently verified.
- **Strict 1-indexed physical page citations:** chunks never span pages, so every retrieved passage keeps its original page number.
- **Digital and scanned PDFs:** falls back to 300 DPI Tesseract OCR when digital extraction finds too little text, and reconstructs multi-column layouts.
- **Embedded vector storage:** LanceDB runs in-process (`backend/data/lancedb/`), with no separate database server or open socket.
- **Hallucination mitigation and citation verification:**
  - Untrusted document chunks are isolated inside `<document_context>` XML boundaries.
  - When evidence is insufficient, the system returns `"Not found in records"` with `evidence_sufficient=False` and zero citations.
  - Server-side validation checks cited chunk IDs against the retrieved context, drops ungrounded citations, and overrides answers without verified support.
- **Streaming upload guard (50 MB):** uploads are streamed in 1 MB chunks and rejected with HTTP 413 as soon as they pass 52,428,800 bytes, without loading the whole file into memory.
- **Privacy-preserving logging:** raw document text, extracted strings, and LLM payloads are never logged.

### Open-source AI stack

| Component | Choice | Rationale |
|---|---|---|
| **Inference model** | **Gemma 4 12B** | Open-weights model by Google DeepMind with instruction following and reasoning, run locally via Ollama with structured JSON output and citation generation. |
| **Embedding model** | **nomic-embed-text** | Open-weights 768-dimensional embedding model with a 2,048-token context window, suited to dense retrieval over contracts and technical documents. |
| **Vector storage** | **LanceDB** | Disk-backed embedded vector store on the Lance columnar format (Apache Arrow). Runs in-process with no separate server. |
| **Document processing** | **PyMuPDF + Tesseract** | PyMuPDF for digital text extraction and rendering; Tesseract for offline OCR with layout analysis. |

#### Why Gemma 4 12B

We chose Gemma 4 12B for its balance of reasoning, long-context support, multimodal capabilities, and practical Ollama integration. We also considered Qwen and Kimi: Qwen 3.5 9B is a strong option for lighter hardware, while Kimi's flagship models target much larger agentic workloads.

This is a project-specific engineering decision, not a claim that Gemma outperforms these models in general. Capabilities and memory needs vary by model version, quantization, context length, and hardware, so performance on contract retrieval and citation accuracy must be judged in the context of the whole application (see [Benchmarks](#benchmarks)).

References: [Gemma 4 model card](https://ai.google.dev/gemma/docs/core/model_card_4) · [Qwen 3.5 9B model card](https://huggingface.co/Qwen/Qwen3.5-9B) · [Kimi K3 model card](https://huggingface.co/moonshotai/Kimi-K3)

### Repository structure

```text
Air-Gapped-RAG/
├── start.sh                   # One-command launcher (Ollama + backend + frontend)
├── backend/                   # FastAPI backend (Python 3.12)
│   ├── app/
│   │   ├── api/v1/            # API endpoints (documents, search, answer)
│   │   ├── core/              # Settings, configuration, custom exceptions
│   │   ├── schemas/           # Pydantic v2 data models & DTOs
│   │   ├── services/          # PDF parsing, OCR, chunking, LanceDB, Ollama
│   │   └── main.py            # FastAPI application factory
│   ├── tests/                 # Automated pytest test suite
│   └── pyproject.toml         # Packaging & dependency specifications
├── frontend/                  # Next.js 16 frontend
│   ├── src/
│   │   ├── app/               # Next.js App Router (layout, page, styles)
│   │   ├── components/        # UI components (Viewer, Upload, QA, Cards)
│   │   └── lib/api.ts         # Type-safe API client
│   └── package.json           # Node / pnpm dependencies
├── scripts/
│   └── demo_air_gapped_rag.py # Repeatable end-to-end demonstration
├── benchmarks/                # Reproducible local performance & quality benchmark
│   ├── corpus.py              # Deterministic synthetic contract generators
│   ├── questions.json         # Predefined questions, expected answers and pages
│   ├── run_benchmark.py       # Harness for latency, memory, citations, abstention
│   └── results/               # Generated JSON + Markdown reports
├── docs/
│   ├── benchmarks.md          # Benchmark methodology, baseline and limitations
│   └── offline-verification.md
├── data/
│   └── uploads/               # Local disk storage for ingested documents
├── .github/                   # CI workflows, issue and PR templates
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── LICENSE                    # MIT License
└── SECURITY.md
```

### Running the parts by hand

`./start.sh` is the easiest way to run everything. To run each part yourself (for example in separate terminals), make sure Ollama is running (`ollama serve`) with both models pulled:

```bash
ollama pull nomic-embed-text
ollama pull gemma4:12b
```

**Backend** (http://localhost:8000, interactive API docs at http://localhost:8000/docs):

```bash
cd backend
uv sync --all-extras
uv run uvicorn app.main:app --reload --port 8000
```

**Frontend** (http://localhost:3000):

```bash
cd frontend
pnpm install
pnpm run dev
```

Configuration is read from environment variables with the `AIR_GAPPED_` prefix (for example `AIR_GAPPED_LLM_MODEL` or `AIR_GAPPED_OLLAMA_BASE_URL`). See `backend/app/core/config.py` for the full list. `./start.sh` respects the same variables, plus `BACKEND_PORT` and `FRONTEND_PORT`.

### Tests

**Backend** (81 tests; they mock Ollama, so they don't need it running, but OCR tests need Tesseract installed):

```bash
cd backend
uv run pytest -v
```

They cover digital text extraction and page ordering, the OCR fallback and multi-column reconstruction, page-aware chunking, the Ollama embedding client, LanceDB indexing and search, prompt isolation, citation validation and strict refusal, HTTP error responses (oversized, corrupt and password-protected PDFs), and the benchmark corpus.

**Frontend:**

```bash
cd frontend
pnpm run lint
pnpm exec tsc --noEmit
pnpm run build
```

### End-to-end demo

`scripts/demo_air_gapped_rag.py` checks the whole pipeline with the real models and no clicking. It generates a 3-page synthetic Master Services Agreement, uploads it, indexes it, and asks 5 questions:

- 3 answerable: the liability cap (`$250,000`, page 2), governing law (`Delaware`, page 3), and confidentiality duration (`3 years`, page 2).
- 2 unanswerable: statutory penalties under Australian law, and an executive's home address. Both must return `"Not found in records"`, `evidence_sufficient=False`, and zero citations.

```bash
# In-process (no server needed, Ollama must be running)
backend/.venv/bin/python scripts/demo_air_gapped_rag.py --local

# Against a running backend
backend/.venv/bin/python scripts/demo_air_gapped_rag.py --url http://127.0.0.1:8000
```

### Benchmarks

`benchmarks/run_benchmark.py` measures ingestion and indexing time, end-to-end answer latency, peak memory, citation correctness against known pages, and strict refusal on unanswerable questions. It uses a deterministic 6-page synthetic contract with 16 predefined questions, and records the hardware, OS, model digests, quantization, and chunking settings next to the results.

```bash
backend/.venv/bin/python benchmarks/run_benchmark.py --local --runs 3
```

The recorded baseline, metric definitions, and limitations are in [`docs/benchmarks.md`](docs/benchmarks.md). Latency and memory numbers apply only to the machine and model build recorded in each report; they are not performance guarantees.

### Offline check (network isolation pending)

The app is designed to run fully offline once dependencies and models are installed. Full physical air-gap isolation and zero network egress have not yet been independently verified. To test it yourself:

1. While online, install everything and pull both models (`./start.sh --pull` does this).
2. Turn off the network:

   ```bash
   networksetup -setairportpower en0 off   # macOS
   sudo nmcli networking off               # Linux
   ```

3. Start the app with `./start.sh --skip-install` and check that the local services respond:

   ```bash
   curl -s http://127.0.0.1:11434/api/tags | grep nomic-embed-text
   curl -s http://127.0.0.1:8000/health
   ```

4. Run the demo: `backend/.venv/bin/python scripts/demo_air_gapped_rag.py --local`
5. Inspect open sockets. Every connection should be on a loopback address (`127.0.0.1` or `[::1]`):

   ```bash
   lsof -i -P -n | grep -E 'python|ollama|node'
   ```

6. Turn the network back on:

   ```bash
   networksetup -setairportpower en0 on    # macOS
   sudo nmcli networking on                # Linux
   ```

More detail is in [`docs/offline-verification.md`](docs/offline-verification.md).

### Known limitations

- **Prototype scope:** built for contract PDFs; not evaluated or certified for production use with medical, classified, or defense records.
- **Network isolation verification pending:** the app is designed to use only local endpoints, but zero network egress in an air-gapped environment has not been formally verified.
- **Hardware:** Gemma 4 12B needs enough RAM/VRAM. Memory and latency depend on hardware, quantization, and context size. A measured baseline from one Apple M4 / 24 GB machine is recorded in [`docs/benchmarks.md`](docs/benchmarks.md); results vary by hardware and model build, and no universal performance guarantees are made.
- **Files:** only PDFs up to 50 MB. Encrypted or password-protected PDFs must be unlocked first.
- **Scan quality:** OCR accuracy drops below about 150 DPI and on handwriting.
- **Single user:** the embedded LanceDB setup is meant for one user on one workstation, not multi-tenant clusters.

### Security and privacy

- **No telemetry:** no third-party tracking scripts, analytics cookies, or phone-home requests in the backend or frontend.
- **Storage isolation:** uploaded files are renamed to random UUIDs, which prevents path traversal and filename fingerprinting.
- **Private logs:** raw document content, extracted text, and vector payloads are never logged.

See [SECURITY.md](SECURITY.md) for reporting vulnerabilities, and [CONTRIBUTING.md](CONTRIBUTING.md) to contribute.

---

## License

This project is licensed under the [MIT License](LICENSE).
