# craft-skills — Plugin Dev Conventions

This is a **Claude Code plugin** (bash scripts + markdown `SKILL.md` files), **not** a frontend app.
The parent `../.claude/CLAUDE.md` (DDD domains, React Query, TanStack Form, Tailwind) describes the
*apps this plugin is used on* — those conventions **do not apply to editing this repo**. Use the
parent only for its cross-cutting rules (git conventions, autonomous-fix discipline).

## Architecture

- **Skills** live in `skills/<name>/SKILL.md`. Wrapper skills are thin delegators to the shared
  policy modules in `skills/_craft-core/` (`core.md`, `profiles.md`, `codex-executor.md`,
  `llm-gating.md`) — edit the core module, not each wrapper, for cross-skill behavior. There are
  20 invocable skills; `_craft-core` is a shared library with no `SKILL.md`.
- **Scripts** live in `scripts/`. `scripts/llm-config.sh` is the single source of truth for
  local-LLM config; every `llm-*.sh` sources it. `bench/` holds the A/B harness.
- **`AGENTS.md` is GENERATED from this file** by `scripts/sync-agents-md.sh` (composes a Codex
  preamble + the parent CLAUDE.md + this file). **Do not hand-edit `AGENTS.md`** — edit this file
  and re-run `scripts/sync-agents-md.sh <project-root>`.

## Hard rules (learned the hard way)

- **Never dispatch an agent to invoke a Skill or MCP tool.** Spawned agents have no plugin access.
  Run `llm-*.sh` and code-review-graph MCP calls as **direct Bash** from the orchestrating skill.
- **Write all prompts sent to local LLMs in English** (better reasoning), even in Russian sessions.
- **Public repo.** No `/Users/alex/...` paths or private-project names (e.g. the sibling app repos)
  in tracked files. `.claude/settings.local.json` and `scripts/llm-config.user.sh` stay gitignored.

## Local LLM (Qwen3.6-35B-A3B, 4-bit MLX via LM Studio)

- **Sampling is locked** (`scripts/llm-config.sh`): `temperature=0.6`, `top_p=0.95`, `top_k=20`,
  `presence_penalty=0.0`. Do **not** lower temp below 0.6 or raise `top_k` toward Gemma's 60 —
  both collapse Qwen quality. Thinking-mode is always on (LM Studio ignores `enable_thinking=false`).
- **Qwen review is broad + exploratory, never convergent.** Use a **fixed two-pass + consensus
  consolidation**, not the Gemma-era "loop until N clean rounds."
- **Empty-content fallback:** every `llm-*.sh` that parses a completion must fall back to
  `reasoning_content` when `content` is empty (MLX/Qwen bug). Present in `llm-implement.sh`,
  `llm-review.sh`, `llm-analyze.sh`, `llm-agent.sh` — replicate it in any new script.
- **Config override chain** (resolved in this order): env var → gitignored
  `scripts/llm-config.user.sh` → committed defaults. `llm_ensure_loaded()` only runs `lms load`
  when `LLM_URL` is the default localhost:1234 endpoint (host-check guard).

## Versioning / release

- **Releases are automated** by `.github/workflows/release-on-main.yml` on push to `main`: it bumps
  the patch version across `package.json` + `.claude-plugin/{plugin,marketplace}.json`, tags, and
  publishes. **Do not hand-edit version fields or create tags.** Add `[skip release]` to commit
  messages that should not trigger a release; the workflow also self-skips on its own bot-author
  commit (recursion guard).
- **License is `GPL-3.0-only`** — keep `package.json`, `.claude-plugin/plugin.json`, and `LICENSE`
  in sync if it ever changes.
- `plugin update` is buggy — run `git -C ~/.claude/plugins/marketplaces/craft-skills pull` first.

## Working in this repo

- This repo's commits **keep** the `Co-Authored-By` trailer (it's an open-source plugin); that is
  the deliberate exception to the parent's no-attribution rule for the private sibling apps.
- Local-model A/B tests use the canonical "7-file notifications dispatch" task (~53s Qwen3.6
  baseline). Already evaluated and rejected — don't re-test without a fresh trigger: Qwen3-Coder,
  Rapid-MLX, DiffusionGemma, Gemma4-MTP (see project memory for the per-model re-eval triggers).
