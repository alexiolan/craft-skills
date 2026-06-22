#!/bin/bash
# Review one or more files using local LLM via LM Studio (with thinking/reasoning)
# Auto-loads the model if not already loaded
# Usage: llm-review.sh <file_path> [focus] [model]                 # single-file (legacy)
#        llm-review.sh --analyze <task> <file1> <file2> ...         # multi-file analysis
#        llm-review.sh <file1> <file2> ... [--focus FOCUS] [--model MODEL]
# Returns: review text to stdout (reasoning is used internally, not printed)
#
# Modes:
#   review  (default) — focus-driven review; 1..N files. With one file the prompt
#           matches the legacy single-file review verbatim.
#   analyze (--analyze) — task-driven analysis of N files (absorbs llm-analyze.sh).
#
# Environment:
#   LLM_URL            - API base URL (default: http://127.0.0.1:1234)
#   LLM_MODEL          - model identifier (default: qwen3.6-35b-a3b)
#   LLM_CONTEXT_LENGTH - context window size (default: 262144)

DIR="$(dirname "$0")"
source "$DIR/llm-config.sh"

MODE="review"
FOCUS=""
TASK=""
FILES=()

# Analyze mode: `--analyze <task> <file...>`
if [ "$1" = "--analyze" ]; then
  MODE="analyze"
  TASK="$2"
  shift 2
  if [ -z "$TASK" ]; then
    echo "Usage: llm-review.sh --analyze <task> <file1> <file2> ..." >&2
    exit 1
  fi
  while [ $# -gt 0 ]; do
    if [ "$1" = "--model" ]; then
      LLM_MODEL="$2"; shift 2
    else
      FILES+=("$1"); shift
    fi
  done
else
  # Review mode. Backward-compatible positional form is:
  #   <file> [focus] [model]
  # We also accept multiple leading file paths plus optional --focus/--model flags.
  # Health check mode (no args or /dev/null) stays as before.
  if [ -z "$1" ] || [ "$1" = "/dev/null" ]; then
    bash "$DIR/llm-check.sh"
    exit 0
  fi

  POSITIONAL=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --focus) FOCUS="$2"; shift 2 ;;
      --model) LLM_MODEL="$2"; shift 2 ;;
      *) POSITIONAL+=("$1"); shift ;;
    esac
  done

  # Disambiguate the legacy positional form `<file> [focus] [model]`:
  # if the 1st positional is a file and the 2nd/3rd are NOT files, treat them
  # as focus/model (legacy). Otherwise treat every positional as a file path.
  if [ ${#POSITIONAL[@]} -ge 1 ] && [ -f "${POSITIONAL[0]}" ] \
     && { [ ${#POSITIONAL[@]} -lt 2 ] || [ ! -f "${POSITIONAL[1]}" ]; }; then
    FILES=("${POSITIONAL[0]}")
    [ -z "$FOCUS" ] && [ -n "${POSITIONAL[1]:-}" ] && FOCUS="${POSITIONAL[1]}"
    [ -n "${POSITIONAL[2]:-}" ] && LLM_MODEL="${POSITIONAL[2]}"
  else
    FILES=("${POSITIONAL[@]}")
  fi

  [ -z "$FOCUS" ] && FOCUS="general code quality"

  if [ ${#FILES[@]} -eq 0 ]; then
    echo "No files provided" >&2
    exit 1
  fi
  # Single-file review keeps the strict not-found error for backward compat.
  if [ ${#FILES[@]} -eq 1 ] && [ ! -f "${FILES[0]}" ]; then
    echo "File not found: ${FILES[0]}" >&2
    exit 1
  fi
fi

# Check server
if ! curl -s --max-time 2 "$LLM_URL" > /dev/null 2>&1; then
  echo "LLM_UNAVAILABLE"
  exit 0
fi

# Auto-load model with correct context length
llm_ensure_loaded

if [ "$MODE" = "analyze" ]; then
  exec python3 "$DIR/_llm_client.py" analyze "$LLM_URL" "$LLM_MODEL" "$TASK" "${FILES[@]}"
else
  exec python3 "$DIR/_llm_client.py" review "$LLM_URL" "$LLM_MODEL" "$FOCUS" "${FILES[@]}"
fi
