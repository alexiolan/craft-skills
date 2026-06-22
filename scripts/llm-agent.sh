#!/bin/bash
# Run a local LLM agent with file access tools
# The LLM autonomously reads files and directories — Claude only receives the final answer
# Usage: llm-agent.sh "<task description>" [working_dir]
# Returns: agent's final answer to stdout
#
# Environment:
#   LLM_URL            - API base URL (default: http://127.0.0.1:1234)
#   LLM_MODEL          - model identifier (default: qwen3.6-35b-a3b)
#   LLM_CONTEXT_LENGTH - context window size (default: 65536)

DIR="$(dirname "$0")"
source "$DIR/llm-config.sh"

TASK="$1"
WORKDIR="${2:-$(pwd)}"

# Check server
if ! curl -s --max-time 2 "$LLM_URL" > /dev/null 2>&1; then
  echo "LLM_UNAVAILABLE"
  exit 0
fi

# Empty task = availability check only
if [ -z "$TASK" ]; then
  echo "LLM_AVAILABLE"
  exit 0
fi

# Auto-load model with correct context length
llm_ensure_loaded

exec python3 "$DIR/_llm_client.py" agent "$LLM_URL" "$LLM_MODEL" "$TASK" "$WORKDIR"
