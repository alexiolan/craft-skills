#!/bin/bash
# Run a local LLM implementation agent with file read/write tools
# Extends llm-agent.sh with write_file, pre-loaded context, and STATUS parsing
# Usage: llm-implement.sh <task-file> <working-dir> <allowed-files> [ref-file1] [ref-file2] ...
# Returns: JSON status to stdout (matching executor-status-schema.json)
#
# Arguments:
#   task-file     - Path to a text file containing the task description
#   working-dir   - Project root directory
#   allowed-files - Comma-separated list of file paths write_file may create/modify
#   ref-file*     - Reference files to pre-load into system prompt context
#
# Environment:
#   LLM_URL            - API base URL (default from llm-config.sh)
#   LLM_MODEL          - model identifier (default from llm-config.sh)
#   LLM_CONTEXT_LENGTH - context window size (default from llm-config.sh)

DIR="$(dirname "$0")"
source "$DIR/llm-config.sh"

TASK_FILE="$1"
WORKDIR="$2"
ALLOWED_FILES="$3"
shift 3
REF_FILES=("$@")

if [ -z "$TASK_FILE" ] || [ -z "$WORKDIR" ] || [ -z "$ALLOWED_FILES" ]; then
  echo '{"status":"BLOCKED","severity":"major","summary":"Missing required arguments","files_changed":[],"exports_added":[],"dependencies_added":[],"concerns":"Usage: llm-implement.sh <task-file> <working-dir> <allowed-files> [ref-files...]","notes":"","deviations":"","routing_hint":""}'
  exit 0
fi

if [ ! -f "$TASK_FILE" ]; then
  echo '{"status":"BLOCKED","severity":"major","summary":"Task file not found","files_changed":[],"exports_added":[],"dependencies_added":[],"concerns":"Task file not found: '"$TASK_FILE"'","notes":"","deviations":"","routing_hint":""}'
  exit 0
fi

# File-size precheck: large single files reduce LLM editing reliability.
# Threshold validated empirically against Gemma; will be re-validated for Qwen3.6.
# Empirically a single ~500 LOC file or combined ref+allowed >2500 LOC pushes timeouts.
# This is ADVISORY (routing_hint) not blocking — the orchestrator decides whether to escalate.
ROUTING_HINT=""
PRECHECK_REASONS=""
MAX_SINGLE_LOC=0
COMBINED_LOC=0
IFS=',' read -ra _ALLOWED_PATHS <<< "$ALLOWED_FILES"
for _f in "${_ALLOWED_PATHS[@]}"; do
  _full="$WORKDIR/$_f"
  if [ -f "$_full" ]; then
    _loc=$(wc -l < "$_full" | tr -d ' ')
    COMBINED_LOC=$((COMBINED_LOC + _loc))
    if [ "$_loc" -gt "$MAX_SINGLE_LOC" ]; then
      MAX_SINGLE_LOC="$_loc"
    fi
  fi
done
for _ref in "${REF_FILES[@]}"; do
  if [ -f "$_ref" ]; then
    _loc=$(wc -l < "$_ref" | tr -d ' ')
    COMBINED_LOC=$((COMBINED_LOC + _loc))
  fi
done
if [ "$MAX_SINGLE_LOC" -gt 480 ]; then
  ROUTING_HINT="consider-sonnet"
  PRECHECK_REASONS="single allowed file is $MAX_SINGLE_LOC LOC (>480 LOC threshold for reliable in-place editing)"
fi
if [ "$COMBINED_LOC" -gt 2500 ]; then
  ROUTING_HINT="consider-sonnet"
  if [ -n "$PRECHECK_REASONS" ]; then
    PRECHECK_REASONS="$PRECHECK_REASONS; combined ref+allowed is $COMBINED_LOC LOC (>2500 LOC threshold)"
  else
    PRECHECK_REASONS="combined ref+allowed is $COMBINED_LOC LOC (>2500 LOC threshold)"
  fi
fi
export ROUTING_HINT PRECHECK_REASONS

# Check server
if ! curl -s --max-time 2 "$LLM_URL" > /dev/null 2>&1; then
  # Use Python to safely emit JSON (avoids shell-escaping pitfalls when ROUTING_HINT/PRECHECK_REASONS contain special chars)
  python3 -c "
import json, os
print(json.dumps({
  'status': 'BLOCKED', 'severity': 'major',
  'summary': 'LLM unavailable',
  'files_changed': [], 'exports_added': [], 'dependencies_added': [],
  'concerns': 'LM Studio not running on $LLM_URL',
  'notes': '', 'deviations': '',
  'routing_hint': os.environ.get('ROUTING_HINT', ''),
  'routing_hint_reasons': os.environ.get('PRECHECK_REASONS', '')
}))"
  exit 0
fi

# Auto-load model
llm_ensure_loaded

# Write ref file paths to a temp file for Python to read.
# The module unlinks this file once it has read the refs; the trap is a
# safety net so an early error (before the module runs) doesn't leak it.
REF_LIST_FILE=$(mktemp)
trap 'rm -f "$REF_LIST_FILE"' EXIT
for ref in "${REF_FILES[@]}"; do
  echo "$ref" >> "$REF_LIST_FILE"
done

python3 "$DIR/_llm_client.py" implement "$LLM_URL" "$LLM_MODEL" "$WORKDIR" "$ALLOWED_FILES" "$TASK_FILE" "$REF_LIST_FILE"
