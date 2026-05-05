#!/bin/bash
# Review a file using local LLM via LM Studio (with thinking/reasoning)
# Auto-loads the model if not already loaded
# Usage: llm-review.sh <file_path> [focus] [model]
# Returns: review text to stdout (reasoning is used internally, not printed)
#
# Environment:
#   LLM_URL            - API base URL (default: http://127.0.0.1:1234)
#   LLM_MODEL          - model identifier (default: qwen3.6-35b-a3b)
#   LLM_CONTEXT_LENGTH - context window size (default: 262144)

source "$(dirname "$0")/llm-config.sh"

FILE="$1"
FOCUS="${2:-general code quality}"
# Allow per-call model override via 3rd arg
if [ -n "$3" ]; then
  LLM_MODEL="$3"
fi

# Health check mode
if [ -z "$FILE" ] || [ "$FILE" = "/dev/null" ]; then
  bash "$(dirname "$0")/llm-check.sh"
  exit 0
fi

if [ ! -f "$FILE" ]; then
  echo "File not found: $FILE" >&2
  exit 1
fi

# Check server
if ! curl -s --max-time 2 "$LLM_URL" > /dev/null 2>&1; then
  echo "LLM_UNAVAILABLE"
  exit 0
fi

# Auto-load model with correct context length
llm_ensure_loaded

FILENAME=$(basename "$FILE")

python3 - "$LLM_URL" "$LLM_MODEL" "$FILE" "$FILENAME" "$FOCUS" <<'PYEOF'
import sys, json, urllib.request, os

url, model, filepath, filename, focus = sys.argv[1:6]
content = open(filepath).read()

prompt = f"""Review the file '{filename}'. Focus on: {focus}.
Report ONLY confirmed issues. Be concise — no filler, no praise, just findings.

File content:
{content}"""

try:
    data = json.dumps({
        "model": model,
        "max_tokens": int(os.environ.get("LLM_MAX_TOKENS_REVIEW", "65536")),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0.6")),
        "top_p": float(os.environ.get("LLM_TOP_P", "0.95")),
        "top_k": int(os.environ.get("LLM_TOP_K", "20")),
        "min_p": float(os.environ.get("LLM_MIN_P", "0.0")),
        "presence_penalty": float(os.environ.get("LLM_PRESENCE_PENALTY", "0.0"))
    }).encode()
    req = urllib.request.Request(
        f"{url}/v1/chat/completions", data=data,
        headers={"Content-Type": "application/json"}
    )
    resp = json.loads(urllib.request.urlopen(req, timeout=600).read())
    msg = resp["choices"][0]["message"]
    answer = msg.get("content", "") or ""
    if answer.strip():
        print(answer)
    else:
        # Defensive fallback for known Qwen3.6 4-bit MLX bug where content is empty
        # but reasoning_content holds the full output (issue jundot/omlx#903).
        reasoning = msg.get("reasoning_content", "") or ""
        if reasoning.strip():
            print("LLM_WARN: empty content, using reasoning_content as fallback", file=sys.stderr)
            print(reasoning)
        else:
            print("LLM_ERROR: empty response")
except Exception as e:
    print(f"LLM_ERROR: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
