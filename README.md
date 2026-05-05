# craft-skills

A [Claude Code](https://claude.ai/code) plugin providing structured development skills for any project.

Replaces generic AI workflows with battle-tested, structured processes: collaborative brainstorming, planning, parallel agent development, testing, systematic debugging, and self-improvement. Works with any tech stack — frontend, backend, or full-stack.

## Installation

```
/plugin marketplace add alexiolan/craft-skills
/plugin install craft-skills@craft-skills
```

### Updating

```
/plugin update craft-skills@craft-skills
```

> **Note:** Claude Code has a known bug where `plugin update` may report "already at latest" even when a new version exists. If that happens, run this in your terminal first, then retry the update:
> ```bash
> git -C ~/.claude/plugins/marketplaces/craft-skills pull --ff-only
> ```

## Quick Start

Once installed, craft-skills activates automatically. Just describe what you want to build:

```
/craft Add a user notifications system
```

**What happens:**

1. **Brainstorm** — Claude explores your codebase, asks clarifying questions one at a time, proposes 2-3 approaches, and collaborates with you on a design
2. **Plan** — Creates a detailed implementation plan with exact file paths, task ordering, and parallel/sequential dependencies
3. **Develop** — Dispatches parallel developer agents, each implementing one task. Agents share state and coordinate via a shared-state file
4. **Test** — Runs browser tests against the implemented feature
5. **Report** — Summarizes what was built, decisions made, and any open items

You approve or redirect at every phase — nothing runs without your sign-off.

**Other entry points:**

```
/implement Add a logout button          # Skip brainstorm, go straight to plan → develop
/architect 03                            # Plan only (reads .claude/prompts/03-*.md)
/debug The API returns 500 on save       # Investigate before fixing — no guessing
/simplify                                # Review recent changes for quality
/reflect project                         # Audit your Claude configs
```

## Skills

### Pipeline Skills (Craft Variants)

All craft variants share the same pipeline: **Brainstorm → Plan → Develop → Test → Report**. They differ in which models handle each phase:

| Skill | Who implements | Who reviews | Requirements |
|---|---|---|---|
| **craft** | Claude (Sonnet) | Claude (Opus/Sonnet) | None |
| **craft-ace** | Qwen3.6 (local LLM) | Qwen3.6 (review loops) | LM Studio |
| **craft-duo** | Claude + Codex (GPT-5) | Claude (Opus/Sonnet) | Codex CLI |
| **craft-local** | Claude (Sonnet) | Claude + Qwen3.6 | LM Studio |
| **craft-squad** | Claude + Codex (GPT-5) | Claude + Qwen3.6 | Codex CLI + LM Studio |

See [Choosing a Variant](#choosing-a-variant) for detailed comparison with real benchmark data.

### Shortcut Skills

| Skill | Description |
|---|---|
| **implement** | Fast pipeline: architect → develop → test. For clear, well-understood requirements. |
| **finalize** | Post-plan pipeline: develop → test. Use when a plan already exists. |
| **architect** | Create an implementation plan. No code written. |
| **develop** | Execute an approved plan using parallel agents. |
| **browser-test** | Run parallel browser-based UI tests. |

### Design-Layer Skills

Deterministic UI-quality gates. Invoked automatically by architect/craft/implement when the feature involves UI (no ambient auto-triggering — explicit, gated).

| Skill | Description |
|---|---|
| **aesthetic-direction** | One-time-per-project design-language contract written to `.claude/aesthetic-direction.md`. Auto-generated on first UI feature, refineable by hand. Invokes `frontend-design` if installed; falls back to observed-tokens template if not. |
| **ux-brief** | Per-feature UX brief with diagnosis + prioritized patches + success criteria, written to `.claude/plans/{feature}/ux-brief.md`. Solo mode uses `frontend-design` alone; combined mode adds `ui-ux-pro-max` for complex UI (triggered by explicit `complexity:` frontmatter or inferred from keywords). |
| **design-review** | Post-develop visual regression + contract audit. Captures screenshots, dispatches Haiku-vision agent against the aesthetic direction and feature brief. Escalates to Sonnet only on MAJOR issues (Haiku-first cost model, ~15-20K tokens per audit). |

**Optional external skills** (auto-detected, silent skip if not installed):
- [`frontend-design`](https://claude.com/plugins/frontend-design) — required for quality briefs; falls back to template if missing
- [`ui-ux-pro-max`](https://github.com/ui-ux-pro-max) — optional for combined mode on complex UI

### Process Skills

| Skill | Description |
|---|---|
| **debug** | Systematic root-cause investigation before attempting any fix. |
| **simplify** | Review changed code for reuse opportunities and architecture compliance. Auto-invoked by `develop` after implementation, before verification. |
| **reuse-index** | One-time-per-project inventory of shared utilities, enums, hooks, and components written to `.claude/reuse-index.md`. Downstream agents (`architect`, `develop`, `simplify`) consult it before writing any new util/type/helper. Same pattern as `aesthetic-direction` but for code-reuse discipline. Project-agnostic scan; no framework assumptions. |
| **reflect** | Audit project configs, maintain skill health, sync upstream. |

## Getting Started

### 1. Set up your project's CLAUDE.md

craft-skills reads your project's `CLAUDE.md` to understand your tech stack, architecture, and conventions. Use the setup prompts to generate one:

**Frontend project:**
```
Read craft-skills/prompts/frontend/migration-prompt.md
```

**Backend project:**
```
Read craft-skills/prompts/backend/migration-prompt.md
```

**New project:**
```
Read craft-skills/prompts/frontend/new-project-prompt.md
Read craft-skills/prompts/backend/new-project-prompt.md
```

**Any other project** — create `.claude/CLAUDE.md` manually describing your:
- Module/package structure and boundaries
- Development commands (build, test, lint)
- Architecture conventions and patterns
- Environment configuration

### 2. Optional: parent CLAUDE.md for multi-project workspaces

If you have multiple projects sharing conventions, put shared rules in a parent CLAUDE.md:

```
workspace/
├── .claude/
│   └── CLAUDE.md              # Shared: architecture rules, patterns, conventions
├── project-a/
│   └── .claude/CLAUDE.md      # Project-specific: modules, routes, env vars
└── project-b/
    └── .claude/CLAUDE.md      # Project-specific: modules, routes, env vars
```

### 3. Start building

```
/craft Add a pricing calculator
```

That's it. The skills handle the rest — reading your CLAUDE.md, exploring your codebase, coordinating agents, and verifying the output.

## Optional Integrations

craft-skills detects and uses these when available. Nothing breaks without them — steps are skipped automatically.

### Local LLM (via LM Studio)

Required by `craft-ace`, `craft-local`, and `craft-squad`. Default model: **Qwen3.6-35B-A3B** (4-bit MLX) — a Mixture-of-Experts thinking model from the Qwen team that pairs ~80 tok/s on Apple Silicon with deep reasoning quality competitive with closed frontier models on agentic-coding benchmarks.

#### Setup

1. Install [LM Studio](https://lmstudio.ai) (v0.3.0 or newer for MLX support)
2. Download the model: search for `qwen/qwen3.6-35b-a3b` and pick the **4-bit MLX** quant (~20 GB on disk, ~19 GB VRAM)
3. Start the local server: **Developer → Start Server** (default port `1234`)
4. Recommended LM Studio model settings:
   - **Context length:** `262144` (lazy KV cache makes this free until you actually use it)
   - **GPU offload:** max
   - Defaults for sampling are overridden by craft-skills scripts — no manual tuning needed

Scripts auto-detect LM Studio, load the model with the right context length, and reuse it across calls.

#### Hardware requirements

| Apple Silicon | Status |
|---|---|
| M1/M2 with 16 GB | Not enough VRAM (need 20 GB) |
| M1/M2/M3 with 32 GB | Works; expect ~50-60 tok/s |
| **M3/M4 Pro/Max with 32 GB+** | **Recommended; 80 tok/s sustained** |
| M1/M2/M3 Ultra | Excellent; 100+ tok/s |

#### Sampling parameters (already configured)

The scripts in `scripts/llm-config.sh` ship with Qwen team's official recommendations for thinking-mode + code tasks:

```bash
LLM_TEMPERATURE=0.6      # do NOT lower below 0.6 — causes reasoning collapse
LLM_TOP_P=0.95
LLM_TOP_K=20             # Qwen-specific (other models use 60+)
LLM_MIN_P=0.0
LLM_PRESENCE_PENALTY=0.0 # 0 for code, 1.5 if you switch to general-purpose tasks
```

#### Override defaults

Three layers, lowest to highest priority:

1. **Defaults** in `scripts/llm-config.sh` — the canonical settings file, edit here for team-wide changes
2. **Personal pin** — copy `scripts/llm-config.user.sh.example` to `scripts/llm-config.user.sh` (gitignored) for local-only overrides:
   ```bash
   cp scripts/llm-config.user.sh.example scripts/llm-config.user.sh
   # edit values you care about, leave the rest commented
   ```
3. **Per-call env vars** — highest priority, useful for one-off experiments:
   ```bash
   LLM_TOP_K=30 LLM_MODEL="other/model" /craft-ace
   ```

> **Heads-up if you're upgrading from a Gemma-based setup:** if you have `export LLM_MODEL=google/gemma-4-26b-a4b` in your `~/.zshrc` or `~/.bashrc` from earlier setups, **remove or update it** — env vars override the new Qwen default and will silently send requests to the wrong model.

#### Troubleshooting

- **Empty response / `LLM_WARN: empty content`** — known LM Studio bug with Qwen3.6 4-bit MLX where the model returns `reasoning_content` but empty `content`. Scripts auto-fall-back to `reasoning_content`. If it happens often, try the 6-bit MLX or 8-bit GGUF quant.
- **Slow first call (~15s overhead)** — model warmup after load. Subsequent calls reuse the loaded weights.
- **Long prompts feel slow** — Qwen prefill speed is ~350 tok/s. A 50K-token context takes ~2 minutes to ingest. Keep individual prompts under 32K when possible.
- **Always reasons even when you want it fast** — Qwen3.6 ignores `/think` `/no_think` soft switches and (currently) `chat_template_kwargs.enable_thinking=false` via LM Studio's OpenAI API. Thinking is always on. For our pipelines this is fine — every step is code-related and benefits from reasoning.

### Codex CLI (via OpenAI)

Required by `craft-duo` and `craft-squad`.

```bash
npm i -g @openai/codex
codex login
```

Codex handles data-layer tasks (types, services, queries) while Claude handles UI and integration. Uses your account's default model (GPT-5 with ChatGPT auth, or specify `codex-mini`/`gpt-5-codex` with API key auth). `AGENTS.md` is auto-generated from your `CLAUDE.md` so Codex inherits project conventions.

### Code review graph

Builds a structural knowledge graph of your codebase with Tree-sitter. Provides blast-radius analysis, semantic search, and dependency queries.

```bash
pip install code-review-graph
code-review-graph install
code-review-graph build
```

### UI/UX review (via ui-ux-pro-max skill)

Reviews UI components for layout quality, interaction patterns, loading/error states, accessibility, and design system consistency. Activates conditionally — only when the project has UI components (`.tsx`, `.vue`, `.svelte` files or a UI framework in CLAUDE.md).

**Used in:**
- `craft` — spec UI review (step 1.8)
- `architect` — plan UI architecture review (step 2)
- `develop` — post-develop UI component review (step 3.5)
- `simplify` — UI anti-pattern detection in changed files

## Benchmarks

> **Note:** numbers below are from a historical run with the previous default model (Gemma 4 26B-A4B, Apr 2026). Re-validation with Qwen3.6-35B-A3B is pending. Based on internal sampling-tuning bench, expect roughly **2× faster wall time** for `craft-ace` runs on the same hardware once these are re-collected.

Real-world benchmark: implementing a complete module (types, service, query hooks, UI component — 10 files, 170 LOC) on a mid-size project. Same feature, same plan, each variant in an isolated git worktree.

### Results

| Metric | craft | craft-ace | craft-duo | craft-squad |
|---|---|---|---|---|
| **Wall time** | 2m 36s | 16m 11s | 5m 42s | 7m 40s |
| **Files created** | 10 | 10 | 10 | 10 |
| **Fix iterations** | 1 | 2 | 0 | 0 |
| **Build pass** | Yes | Yes | Yes | Yes |
| **Data layer executor** | Claude Sonnet | Gemma (local) | Codex (GPT-5) | Codex (GPT-5) |
| **UI executor** | Claude Sonnet | Gemma + Sonnet fallback | Claude Sonnet | Claude Sonnet |
| **Codex tasks** | — | — | 3/3 clean | 3/3 clean |
| **Gemma tasks** | — | 2/4 clean | — | review only |

### Delegation Ratio

How the 170 lines of code are distributed across executors:

| Task | LOC | craft | craft-ace | craft-duo | craft-squad |
|---|---|---|---|---|---|
| Models (types) | 28 | Claude | Gemma | Codex | Codex |
| Service (API layer) | 28 | Claude | Gemma | Codex | Codex |
| Queries (data hooks) | 36 | Claude | Gemma | Codex | Codex |
| Barrel exports | 4 | Claude | Claude | Claude | Claude |
| UI component | 74 | Claude | Gemma | Claude | Claude |
| **Claude LOC** | | **170 (100%)** | **4 (2%)** | **78 (46%)** | **78 (46%)** |
| **Delegated LOC** | | **0** | **166 (98%)** | **92 (54%)** | **92 (54%)** |

### Claude Token Economy

| | craft | craft-ace | craft-duo | craft-squad |
|---|---|---|---|---|
| **Total Claude tokens** | 24,606 | 38,572 | 61,779 | 45,137 |
| **Implementation tokens** | ~24K | ~4K | ~30K | ~25K |
| **Orchestration overhead** | ~1K | ~35K | ~32K | ~20K |

| Variant | Claude implementation savings | Quality |
|---|---|---|
| **craft** | Baseline | 1 fix iteration |
| **craft-ace** | **~83% fewer** | 2 fix iterations (minor) |
| **craft-duo** | ~0%* | 0 fix iterations |
| **craft-squad** | ~0%* | 0 fix iterations + review |

*\* duo/squad use more total Claude tokens due to orchestration overhead. The savings come from Codex tokens being cheaper and from parallelization on larger features.*

### How craft-ace Achieves 83% Savings

`craft-ace` offloads implementation and reviews to a local LLM (Qwen3.6-35B-A3B), keeping Claude for orchestration only:

| Role | Model | Cost |
|---|---|---|
| Orchestrator, brainstorm, integration | Claude Opus | Paid |
| Spec and plan reviews (up to 4 rounds) | Qwen3.6 | Free |
| Data layer implementation | Qwen3.6 | Free |
| UI component implementation | Qwen3.6 first, Sonnet fallback | Mostly free |
| Post-develop review | Qwen3.6 | Free |

**How it works:** The orchestrator selects reference files from the codebase (via knowledge graph or glob), `llm-implement.sh` sends the task + references to Qwen3.6, the model writes files using a scope-restricted `write_file` tool, and returns structured JSON status. If the local model fails, Sonnet takes over with the local attempt as context.

**Trade-off:** Slower wall time vs pure-Claude (local inference adds latency, though Qwen3.6 is ~2× faster than the previous Gemma default) and occasional minor fixes needed (hallucinated names, import ordering). Best for cost-conscious development across multiple features.

### Choosing a Variant

| Variant | Best for | Trade-offs | Requirements |
|---|---|---|---|
| **craft** | Day-to-day development. Fast iteration, quick features, bug fixes. Simplest and most reliable. | Fastest (2-3 min). No external dependencies. Slight quality variance (1 fix iteration typical). | None |
| **craft-ace** | Cost-conscious development. Multiple features, data-heavy work. | ~83% fewer Claude tokens. ~3× slower wall time vs `craft`. Occasional minor fixes. | LM Studio + Qwen3.6 |
| **craft-duo** | Large features where parallelism matters. 10+ tasks, want wall-time reduction. | Codex produces clean code, but orchestration overhead offsets token savings on small features. | Codex CLI |
| **craft-local** | High-stakes features. Same as craft + Qwen3.6 reviewing specs, plans, and code. | +30% wall time for review passes. No cost savings — quality investment. | LM Studio + Qwen3.6 |
| **craft-squad** | Maximum coverage on critical features. All three AIs contribute. | Most thorough but slowest. Local-LLM review may flag false positives on simple features. | Codex CLI + LM Studio |

**Decision flowchart:**

```
Need to build something?
  → Quick fix or small feature?              → craft
  → Large feature?
      → Have LM Studio?
          → Want to save money?              → craft-ace
          → Want deeper review?              → craft-local
      → Have Codex CLI?
          → Want parallel execution?         → craft-duo
      → Have both? High stakes?              → craft-squad
  → Not sure?                                → craft (always works)
```

> Benchmarks represent a single run on one feature type. Results vary by feature complexity — larger features with more data-layer tasks show greater delegation benefits. All variants include graceful fallback: if an external service is unavailable, tasks automatically fall back to Claude.

## Architecture

<details>
<summary>Directory structure (click to expand)</summary>

```
craft-skills/
├── skills/
│   ├── _craft-core/             # Shared pipeline logic (profiles, gating, executors)
│   ├── craft/SKILL.md           # Base craft pipeline
│   ├── craft-ace/SKILL.md       # Local LLM implementer variant
│   ├── craft-duo/SKILL.md       # Codex co-executor variant
│   ├── craft-local/SKILL.md     # Local LLM review variant
│   ├── craft-squad/SKILL.md     # All three agents variant
│   ├── implement/SKILL.md       # Fast pipeline (architect → develop → test)
│   ├── finalize/SKILL.md        # Post-plan pipeline (develop → test)
│   ├── architect/               # Planning (SKILL.md + architect-prompt.md)
│   ├── develop/                 # Execution (SKILL.md + implementer-prompt.md + codex-prompt.md)
│   ├── browser-test/            # Testing (SKILL.md + tester-prompt.md)
│   ├── debug/SKILL.md
│   ├── simplify/SKILL.md
│   ├── reflect/SKILL.md
│   ├── llm-review/              # Local LLM review reference
│   ├── graph-explore/           # Knowledge graph reference
│   └── bootstrap/SKILL.md       # SessionStart auto-trigger
├── scripts/                     # LLM and Codex dispatch scripts
├── hooks/                       # SessionStart hook
├── prompts/
│   ├── frontend/                # Frontend migration + setup prompts
│   └── backend/                 # Backend migration + setup prompts
├── references/                  # Tech-specific reference docs
└── package.json
```

</details>

### Methodology

craft-skills absorbs proven workflows from [superpowers](https://github.com/obra/superpowers):

| From superpowers | Used in | What was kept |
|---|---|---|
| brainstorming | craft | One-question-at-a-time, 2-3 approaches, incremental validation |
| writing-plans | craft + architect | Bite-sized tasks, no placeholders, complete code in every step |
| subagent-driven-development | develop | Fresh agent per task, two-stage review |
| verification-before-completion | all skills | No completion claims without evidence |
| systematic-debugging | debug | Four-phase investigation before fixing |

The `reflect evolve` mode checks the superpowers repo for useful upstream changes and proposes adaptations.

## License

[GPL-3.0](LICENSE)
