# Superpowers Sync Status

## Last Sync
- **Date:** 2026-06-22
- **Version:** 6.0.3
- **Repository:** https://github.com/obra/superpowers

## Absorbed Methodology

| Superpowers Skill | Absorbed Into | Key Ideas Kept |
|---|---|---|
| brainstorming | craft | Business requirement exploration, one-question-at-a-time, 2-3 approaches, section-by-section approval, spec self-review |
| writing-plans | craft + architect | Bite-sized tasks (2-5 min), no placeholders, complete code in every step, file structure mapping; Global Constraints block, per-task Interfaces (Consumes/Produces), reviewer-gate right-sizing (v6.0.0) |
| subagent-driven-development | develop | Fresh agent per task, two-stage review (spec compliance + code quality); pre-flight plan scan, whole-branch final review, progress-ledger resume, ⚠️ can't-verify-from-diff verdict, explicit-model-everywhere, anti-suppression review guard (v6.0.0) |
| dispatching-parallel-agents | develop | Focused scope per agent, self-contained context, specific output expectations |
| verification-before-completion | all pipeline skills | Iron law: no completion claims without fresh verification evidence |
| systematic-debugging | debug | Four phases: root cause, pattern analysis, hypothesis, implementation |
| using-superpowers | bootstrap | Skill awareness, rationalization prevention, auto-trigger rules |
| finishing-a-development-branch | finish | Verify clean → present commit/PR/merge/cleanup → execute in current checkout (no worktrees) — added v2, previously dropped |

## Changelog

### 2026-03-30 — Initial absorption from v5.0.5
- Created craft-skills package absorbing methodology from superpowers 5.0.5
- Dropped: visual companion, git-worktrees, TDD, writing-skills, receiving/requesting code review, finishing-a-development-branch

### 2026-04-02 — Sync to v5.0.7
- **Adopted:** Plan header for agentic workers (architect-prompt.md), implementer status codes DONE/DONE_WITH_CONCERNS/NEEDS_CONTEXT/BLOCKED (develop SKILL.md + implementer-prompt.md)
- **Already present:** HARD-GATE on brainstorming (craft), spec self-review (craft), user review gate (craft), instruction priority hierarchy (bootstrap), scope assessment/decomposition (craft)
- **Skipped:** Visual companion (we use browser-test post-implementation), model selection guidance (not relevant — single model), multi-platform support (Claude Code only), TDD/code-review/writing-skills/finishing-branch (intentionally dropped)

### 2026-06-22 — Sync to v6.0.3
- **Adopted (plan structure → architect + craft):** Global Constraints block, per-task Interfaces (Consumes/Produces), reviewer-gate task right-sizing.
- **Adopted (develop):** pre-flight plan-conflict scan; whole-branch opus review (Step 3.9); durable `.craft-progress.md` ledger for resume-after-compaction; explicit `model` on every dispatch; ⚠️ cannot-verify-from-diff verdict + anti-suppression guard in review prompts; conditional TDD red-green evidence in the implementer report.
- **Deliberately NOT adopted:** collapsing review to a single capable-model reviewer (conflicts with our local-LLM two-pass consensus design — we kept the topology and only added the ⚠️ verdict).
- **Skipped (not applicable):** multi-harness support (Kimi/Pi/Antigravity/OpenCode/Cursor), brainstorming visual-companion security (we dropped the companion), TDD step structure, worktree relocation (we dropped worktrees), evals submodule.
