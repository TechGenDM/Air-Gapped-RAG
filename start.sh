#!/usr/bin/env bash
#
# start.sh: start the whole Air-Gapped RAG stack with one command.
#
#   ./start.sh                 check Ollama + models, install deps, start backend and frontend
#   ./start.sh --pull          also pull any missing Ollama models (several GB for the LLM)
#   ./start.sh --skip-install  skip `uv sync` and `pnpm install`
#
# Press Ctrl+C to stop everything this script started.
#
# Overrides (same variables the backend reads):
#   AIR_GAPPED_OLLAMA_BASE_URL  (default http://127.0.0.1:11434)
#   AIR_GAPPED_EMBEDDING_MODEL  (default nomic-embed-text)
#   AIR_GAPPED_LLM_MODEL        (default gemma4:12b)
#   BACKEND_PORT                (default 8000)
#   FRONTEND_PORT               (default 3000)

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

OLLAMA_URL="${AIR_GAPPED_OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
EMBEDDING_MODEL="${AIR_GAPPED_EMBEDDING_MODEL:-nomic-embed-text}"
LLM_MODEL="${AIR_GAPPED_LLM_MODEL:-gemma4:12b}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

PULL_MODELS=0
SKIP_INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --pull) PULL_MODELS=1 ;;
    --skip-install) SKIP_INSTALL=1 ;;
    -h|--help) sed -n '3,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see ./start.sh --help)" >&2; exit 2 ;;
  esac
done

if [ -t 1 ]; then
  BOLD=$'\033[1m'; RED=$'\033[31m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'
  BLUE=$'\033[34m'; MAGENTA=$'\033[35m'; CYAN=$'\033[36m'; RESET=$'\033[0m'
else
  BOLD=""; RED=""; GREEN=""; YELLOW=""; BLUE=""; MAGENTA=""; CYAN=""; RESET=""
fi

info() { printf '%s==>%s %s\n' "$BLUE$BOLD" "$RESET" "$*"; }
ok()   { printf '%s ok%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '%swarn%s %s\n' "$YELLOW" "$RESET" "$*" >&2; }
die()  { printf '%serror%s %s\n' "$RED$BOLD" "$RESET" "$*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# Process tracking and clean shutdown
# ---------------------------------------------------------------------------
PIDS=()
STARTED_OLLAMA_PID=""
SHUTTING_DOWN=0

kill_tree() {
  local pid="$1" sig="${2:-TERM}" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do
    kill_tree "$child" "$sig"
  done
  kill "-$sig" "$pid" 2>/dev/null || true
}

cleanup() {
  [ "$SHUTTING_DOWN" -eq 1 ] && return
  SHUTTING_DOWN=1
  trap - INT TERM EXIT
  # Nothing was started yet (e.g. a preflight check failed): exit quietly.
  if [ "${#PIDS[@]}" -eq 0 ] && [ -z "$STARTED_OLLAMA_PID" ]; then return; fi
  echo
  info "Shutting down..."
  local pid
  for pid in ${PIDS[@]+"${PIDS[@]}"}; do kill_tree "$pid" TERM; done
  if [ -n "$STARTED_OLLAMA_PID" ]; then kill_tree "$STARTED_OLLAMA_PID" TERM; fi
  # Give processes a moment to exit, then force anything left.
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    local alive=0
    for pid in ${PIDS[@]+"${PIDS[@]}"} $STARTED_OLLAMA_PID; do
      kill -0 "$pid" 2>/dev/null && alive=1
    done
    [ "$alive" -eq 0 ] && break
    sleep 0.5
  done
  for pid in ${PIDS[@]+"${PIDS[@]}"} $STARTED_OLLAMA_PID; do kill_tree "$pid" KILL; done
  ok "Stopped."
}
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
trap cleanup EXIT

# ---------------------------------------------------------------------------
# 1. Prerequisites
# ---------------------------------------------------------------------------
info "Checking prerequisites"
missing=0
for cmd in uv pnpm node ollama curl; do
  if command -v "$cmd" >/dev/null 2>&1; then
    ok "$cmd"
  else
    warn "$cmd is not installed"
    missing=1
  fi
done
[ "$missing" -eq 0 ] || die "Install the missing tools above (see README) and run again."
if command -v tesseract >/dev/null 2>&1; then
  ok "tesseract"
else
  warn "tesseract not found: scanned PDFs will not be OCR'd (brew install tesseract)"
fi

port_in_use() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }
port_in_use "$BACKEND_PORT" && die "Port $BACKEND_PORT is already in use. Stop whatever is using it (lsof -nP -iTCP:$BACKEND_PORT) or set BACKEND_PORT."
port_in_use "$FRONTEND_PORT" && die "Port $FRONTEND_PORT is already in use. Stop whatever is using it (lsof -nP -iTCP:$FRONTEND_PORT) or set FRONTEND_PORT."

# ---------------------------------------------------------------------------
# 2. Ollama server and models
# ---------------------------------------------------------------------------
info "Checking Ollama at $OLLAMA_URL"
ollama_up() { curl -sf --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null 2>&1; }

if ollama_up; then
  ok "Ollama is running"
else
  info "Ollama is not running, starting 'ollama serve'"
  OLLAMA_LOG="${TMPDIR:-/tmp}"; OLLAMA_LOG="${OLLAMA_LOG%/}/air-gapped-rag-ollama.log"
  # Bind ollama serve to the same host:port the backend will call.
  OLLAMA_HOST="${OLLAMA_URL#*://}" ollama serve >"$OLLAMA_LOG" 2>&1 &
  STARTED_OLLAMA_PID=$!
  for _ in $(seq 1 30); do
    ollama_up && break
    kill -0 "$STARTED_OLLAMA_PID" 2>/dev/null || die "ollama serve exited early. Log: $OLLAMA_LOG"
    sleep 1
  done
  ollama_up || die "Ollama did not come up within 30s. Log: $OLLAMA_LOG"
  ok "Ollama started (will be stopped on exit). Log: $OLLAMA_LOG"
fi

installed_models="$(curl -sf --max-time 5 "$OLLAMA_URL/api/tags" | grep -o '"name":"[^"]*"' | sed 's/"name":"//; s/"$//')"
has_model() {
  local want="$1"
  case "$want" in *:*) ;; *) want="$want:latest" ;; esac
  printf '%s\n' "$installed_models" | grep -qxF "$want"
}

for model in "$EMBEDDING_MODEL" "$LLM_MODEL"; do
  if has_model "$model"; then
    ok "model $model"
  elif [ "$PULL_MODELS" -eq 1 ]; then
    info "Pulling $model (this can take a while)"
    ollama pull "$model" || die "Failed to pull $model"
    ok "model $model"
  else
    die "Ollama model '$model' is not pulled. Run 'ollama pull $model' or './start.sh --pull'."
  fi
done

# ---------------------------------------------------------------------------
# 3. Dependencies
# ---------------------------------------------------------------------------
if [ "$SKIP_INSTALL" -eq 0 ]; then
  info "Syncing backend dependencies (uv sync)"
  (cd "$BACKEND_DIR" && uv sync --all-extras --quiet) || die "uv sync failed"
  ok "backend dependencies"
  info "Installing frontend dependencies (pnpm install)"
  (cd "$FRONTEND_DIR" && pnpm install --frozen-lockfile --silent) || die "pnpm install failed"
  ok "frontend dependencies"
fi

# ---------------------------------------------------------------------------
# 4. Start backend and frontend
# ---------------------------------------------------------------------------
# Prefix every line of a service's output with a colored tag.
prefix() {
  local tag="$1"
  while IFS= read -r line || [ -n "$line" ]; do
    printf '%s %s\n' "$tag" "$line"
  done
}

info "Starting backend on http://127.0.0.1:$BACKEND_PORT"
(
  cd "$BACKEND_DIR"
  exec uv run uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" 2>&1
) > >(prefix "${CYAN}[backend] ${RESET}") &
PIDS+=("$!")

info "Starting frontend on http://localhost:$FRONTEND_PORT"
(
  cd "$FRONTEND_DIR"
  export NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-http://127.0.0.1:$BACKEND_PORT}"
  exec pnpm exec next dev --port "$FRONTEND_PORT" 2>&1
) > >(prefix "${MAGENTA}[frontend]${RESET}") &
PIDS+=("$!")

wait_for() {
  local name="$1" url="$2" pid="$3" seconds="$4"
  for _ in $(seq 1 "$seconds"); do
    curl -sf --max-time 2 -o /dev/null "$url" && return 0
    kill -0 "$pid" 2>/dev/null || die "$name exited during startup (see its log above)."
    sleep 1
  done
  die "$name did not respond at $url within ${seconds}s."
}

wait_for "Backend" "http://127.0.0.1:$BACKEND_PORT/health" "${PIDS[0]}" 60
wait_for "Frontend" "http://localhost:$FRONTEND_PORT" "${PIDS[1]}" 90

echo
printf '%s\n' "${GREEN}${BOLD}Air-Gapped RAG is running.${RESET}"
printf '  App:       %s\n' "http://localhost:$FRONTEND_PORT"
printf '  API docs:  %s\n' "http://127.0.0.1:$BACKEND_PORT/docs"
printf '  Models:    %s (embeddings), %s (answers)\n' "$EMBEDDING_MODEL" "$LLM_MODEL"
printf '  Press Ctrl+C to stop.\n\n'

# Stay in the foreground until a service dies or the user presses Ctrl+C.
while :; do
  for pid in "${PIDS[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      warn "A service stopped unexpectedly; shutting down the rest."
      exit 1
    fi
  done
  sleep 1
done
