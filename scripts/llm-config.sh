#!/bin/bash
# ============================================================================
# craft-skills LLM SETTINGS FILE
# ============================================================================
# This is THE single source of truth for local-LLM configuration. All
# `llm-*.sh` scripts source this file at startup to inherit defaults.
#
# THREE WAYS TO OVERRIDE (lowest to highest priority):
#
#   1. Defaults below — committed to repo, affects all team members.
#
#   2. Personal pin — create `scripts/llm-config.user.sh` (gitignored) and
#      use `export LLM_X="${LLM_X:-myvalue}"`. Beats the default but still
#      loses to env vars (recommended pattern). Use plain `export LLM_X=val`
#      to override env vars too — only when you really mean to ignore --env.
#      See `llm-config.user.sh.example` for the template.
#
#   3. Per-call env vars — highest priority:
#        LLM_TOP_K=30 LLM_MODEL=other bash scripts/llm-review.sh foo.ts
#
# The chain works because user file is sourced BEFORE defaults are applied,
# and both use the `${VAR:-fallback}` pattern. The end result:
#   env-var > user-file (recommended pattern) > defaults here.
#
# Defaults below are tuned for Qwen3.6-35B-A3B (4-bit MLX) on Apple Silicon —
# official Qwen team recommendations for thinking-mode + code tasks.
# See README "Local LLM" section for hardware requirements and rationale.
# ============================================================================

# --- User overrides (gitignored, sourced FIRST) -----------------------------
# Sourcing before defaults lets the recommended `${VAR:-...}` pattern in
# the user file pick up env-var overrides correctly. Path detection works
# in both bash and zsh.
if [ -n "${BASH_SOURCE[0]:-}" ]; then
  __llm_config_path="${BASH_SOURCE[0]}"
elif [ -n "${ZSH_VERSION:-}" ]; then
  # zsh: ${(%):-%x} expands to the current script's path when sourced
  __llm_config_path="${(%):-%x}"
else
  __llm_config_path="$0"
fi
__llm_config_dir="$(cd "$(dirname "$__llm_config_path")" 2>/dev/null && pwd)"
if [ -n "$__llm_config_dir" ] && [ -f "$__llm_config_dir/llm-config.user.sh" ]; then
  source "$__llm_config_dir/llm-config.user.sh"
fi
unset __llm_config_path __llm_config_dir

# --- Model selection ---------------------------------------------------------
export LLM_MODEL="${LLM_MODEL:-qwen3.6-35b-a3b}"
export LLM_URL="${LLM_URL:-http://127.0.0.1:1234}"
export LLM_CONTEXT_LENGTH="${LLM_CONTEXT_LENGTH:-262144}"
export LMS="${LMS:-${HOME}/.lmstudio/bin/lms}"

# --- Sampling parameters -----------------------------------------------------
# Do NOT lower temperature below 0.6 for thinking models — causes repetition
# loops and reasoning collapse. presence_penalty=0 is specifically for code
# (Qwen team recommends 1.5 for general-purpose tasks).
export LLM_TEMPERATURE="${LLM_TEMPERATURE:-0.6}"
export LLM_TOP_P="${LLM_TOP_P:-0.95}"
export LLM_TOP_K="${LLM_TOP_K:-20}"
export LLM_MIN_P="${LLM_MIN_P:-0.0}"
export LLM_PRESENCE_PENALTY="${LLM_PRESENCE_PENALTY:-0.0}"
export LLM_REPETITION_PENALTY="${LLM_REPETITION_PENALTY:-1.0}"

# --- Per-role max_tokens budgets --------------------------------------------
# Qwen thinking mode burns 80-90% of the budget on reasoning, so budgets must
# be generous or the model gets cut mid-thought. The model self-regulates
# output length, so high ceilings cost nothing when unused.
export LLM_MAX_TOKENS_AGENT="${LLM_MAX_TOKENS_AGENT:-32768}"
export LLM_MAX_TOKENS_IMPLEMENT="${LLM_MAX_TOKENS_IMPLEMENT:-49152}"
export LLM_MAX_TOKENS_REVIEW="${LLM_MAX_TOKENS_REVIEW:-65536}"
export LLM_MAX_TOKENS_ANALYZE="${LLM_MAX_TOKENS_ANALYZE:-65536}"

# --- Derived values ----------------------------------------------------------
# Short model name for grep matching (e.g., "lmstudio-community/qwen3.6-35b-a3b" → "qwen3.6-35b-a3b")
export LLM_MODEL_SHORT=$(echo "$LLM_MODEL" | sed 's|.*/||')

# --- Helpers ----------------------------------------------------------------
# Ensure the configured model is loaded with the correct context length.
# Call this from any script that needs the model ready before making API calls.
#
# Skips silently when LLM_URL points at anything other than the default LM Studio
# endpoint (localhost:1234) — the `lms` CLI only manages the local LM Studio
# process, so calling it when the user is targeting an alternate runtime
# (mlx-lm.server, Rapid-MLX, remote LM Studio host, etc) would silently load a
# duplicate model into LM Studio and cause memory contention with the runtime
# the user actually intends to use.
llm_ensure_loaded() {
  [ -x "$LMS" ] || return 0
  case "$LLM_URL" in
    http://127.0.0.1:1234|http://127.0.0.1:1234/|http://localhost:1234|http://localhost:1234/) ;;
    *) return 0 ;;
  esac
  local loaded
  loaded=$("$LMS" ps 2>/dev/null | grep -c "$LLM_MODEL_SHORT")
  if [ "$loaded" -eq 0 ]; then
    "$LMS" load "$LLM_MODEL" -c "$LLM_CONTEXT_LENGTH" >/dev/null 2>&1
  else
    local ctx
    ctx=$("$LMS" ps 2>/dev/null | grep "$LLM_MODEL_SHORT" | grep -oE '\b[0-9]{4,6}\b' | head -1)
    if [ -n "$ctx" ] && [ "$ctx" -lt "$LLM_CONTEXT_LENGTH" ] 2>/dev/null; then
      "$LMS" unload "$LLM_MODEL" >/dev/null 2>&1
      sleep 2
      "$LMS" load "$LLM_MODEL" -c "$LLM_CONTEXT_LENGTH" >/dev/null 2>&1
    fi
  fi
}
