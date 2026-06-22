#!/usr/bin/env python3
"""Shared local-LLM client core for the craft-skills `llm-*.sh` scripts.

This module is BOTH importable (unit tests / other tooling) and runnable as a
CLI (`python3 _llm_client.py <mode> ...`). It centralizes the request/usage/
tool-dispatch loop, tool definitions, metrics, and sampling so the bash
wrappers (`llm-agent.sh`, `llm-implement.sh`, `llm-review.sh`) stay thin.

All configuration flows in via `os.environ` exactly as before — the bash
wrappers `source llm-config.sh` and Python inherits the exported vars as a
child process.

Modes:
  agent      <url> <model> <task> <workdir>
  implement  <url> <model> <workdir> <allowed_files> <task_file> <ref_list_file>
  review     <url> <model> <focus> <file1> [file2 ...]
  analyze    <url> <model> <task>  <file1> [file2 ...]
"""

import json
import os
import subprocess
import sys
import time
import urllib.request


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

# Canonical single read_file description (the two scripts had slightly different
# prose — this is one of the 3 intentional model-facing deltas).
_READ_FILE_DESC = (
    "Read the contents of a file. Use this to examine source code, configs, "
    "or any text file."
)

_READ_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": _READ_FILE_DESC,
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path from project root"}
            },
            "required": ["path"],
        },
    },
}

_LIST_DIR_TOOL = {
    "type": "function",
    "function": {
        "name": "list_dir",
        "description": "List files and directories at a path. Returns names with / suffix for directories.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path from project root (use '.' for root)"}
            },
            "required": ["path"],
        },
    },
}

_SEARCH_CODE_TOOL = {
    "type": "function",
    "function": {
        "name": "search_code",
        "description": "Search for a pattern in files. Returns matching lines with file paths.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Search pattern (regex supported)"},
                "path": {"type": "string", "description": "Directory to search in (default: '.')"},
            },
            "required": ["pattern"],
        },
    },
}

_WRITE_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write content to a file. Only allowed for files in the task scope.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path from project root"},
                "content": {"type": "string", "description": "Full file content to write"},
            },
            "required": ["path", "content"],
        },
    },
}

_GIT_LOG_TOOL = {
    "type": "function",
    "function": {
        "name": "git_log",
        "description": "Show git commit history. Use to understand recent changes, find when a file was modified, or trace who changed what.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File or directory to show history for (optional, empty for all)"},
                "count": {"type": "integer", "description": "Number of commits to show (default: 10)"},
            },
        },
    },
}

_GIT_DIFF_TOOL = {
    "type": "function",
    "function": {
        "name": "git_diff",
        "description": "Show changes in the working directory or between commits. Use to review what was modified.",
        "parameters": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "description": "Git ref to diff against (e.g. 'HEAD~3', 'main', a commit hash). Default: staged + unstaged changes."}
            },
        },
    },
}


def make_tools(write=False, git=False):
    """Return the shared tool defs.

    Always includes read_file/list_dir/search_code. Appends write_file when
    ``write`` is set, and git_log+git_diff when ``git`` is set.
    """
    tools = [_READ_FILE_TOOL, _LIST_DIR_TOOL, _SEARCH_CODE_TOOL]
    if write:
        tools.append(_WRITE_FILE_TOOL)
    if git:
        tools.append(_GIT_LOG_TOOL)
        tools.append(_GIT_DIFF_TOOL)
    return tools


# ---------------------------------------------------------------------------
# Tool executor
# ---------------------------------------------------------------------------

def make_executor(workdir, *, allowed_files=None, files_written=None, get_total=lambda: 0):
    """Build the ``execute_tool(name, args)`` closure for a given workdir.

    ``get_total`` is a callable returning the running total of tool-content
    bytes seen so far (used to tighten the read_file truncation budget). When
    ``allowed_files`` is provided the write_file tool enforces the scope list;
    ``files_written`` (a list) records successful writes.
    """

    def execute_tool(name, args):
        try:
            if name == "read_file":
                filepath = os.path.join(workdir, args["path"])
                if not os.path.isfile(filepath):
                    return f"Error: File not found: {args['path']}"
                with open(filepath) as f:
                    content = f.read()
                # Limit file size to prevent context overflow.
                max_size = 8000 if get_total() > 10000 else 15000
                if len(content) > max_size:
                    # Unified truncation suffix: always include ", N total".
                    content = content[:max_size] + f"\n... (truncated at {max_size} chars, {len(content)} total)"
                return content

            elif name == "list_dir":
                dirpath = os.path.join(workdir, args["path"])
                if not os.path.isdir(dirpath):
                    return f"Error: Directory not found: {args['path']}"
                entries = []
                for entry in sorted(os.listdir(dirpath)):
                    full = os.path.join(dirpath, entry)
                    if entry.startswith("."):
                        continue
                    entries.append(f"{entry}/" if os.path.isdir(full) else entry)
                return "\n".join(entries[:100])

            elif name == "search_code":
                search_path = os.path.join(workdir, args.get("path", "."))
                result = subprocess.run(
                    ["grep", "-rn", "--include=*.ts", "--include=*.tsx", "--include=*.md",
                     args["pattern"], search_path],
                    capture_output=True, text=True, timeout=10,
                )
                output = result.stdout
                if len(output) > 10000:
                    output = output[:10000] + "\n... (truncated)"
                return output or "No matches found"

            elif name == "git_log":
                cmd = ["git", "-C", workdir, "log", "--oneline",
                       f"-{args.get('count', 10)}"]
                path = args.get("path", "")
                if path:
                    cmd += ["--", path]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                return result.stdout or "No git history found"

            elif name == "git_diff":
                ref = args.get("ref", "")
                # Return stat summary only — agent should use read_file for specific files.
                cmd = ["git", "-C", workdir, "diff", "--stat"]
                if ref:
                    cmd.append(ref)
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                output = result.stdout
                if not output:
                    return "No changes found"
                return f"{output}\nTo see the actual changes, use read_file on the files listed above."

            elif name == "write_file":
                rel_path = args["path"]
                # Path restriction: no absolute paths, no traversal.
                if rel_path.startswith("/") or ".." in rel_path:
                    return f"ERROR: path must be relative and cannot contain '..'. Got: {rel_path}"
                # Scope restriction: check allowed list.
                if allowed_files is not None and rel_path not in allowed_files:
                    return f"ERROR: path not in task scope. Allowed: {', '.join(allowed_files)}. If this file is necessary, report NEEDS_CONTEXT with the path in your concerns."
                filepath = os.path.join(workdir, rel_path)
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                if os.path.exists(filepath):
                    print(f"WARN: overwriting existing file {rel_path}", file=sys.stderr)
                # Atomic write: temp file + rename.
                tmp_path = filepath + ".tmp"
                with open(tmp_path, "w") as f:
                    f.write(args["content"])
                os.rename(tmp_path, filepath)
                if files_written is not None:
                    files_written.append(rel_path)
                return f"OK: wrote {len(args['content'])} chars to {rel_path}"

            else:
                return f"Error: unknown tool '{name}' — use only the provided tools."

        except Exception as e:
            return f"Error: {e}"

    return execute_tool


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def new_metrics():
    """Return a fresh metrics dict (identical shape to the inline versions)."""
    return {
        "iterations": 0,
        "tool_calls": {},
        "iteration_timings_s": [],
        "iteration_prompt_tokens": [],
        "iteration_completion_tokens": [],
        "total_prompt_tokens": 0,
        "total_completion_tokens": 0,
        "exit_reason": None,
        "wall_clock_total_s": None,
    }


def emit_metrics(metrics, start_ts):
    """Finalize wall-clock, write LLM_METRICS_FILE (best-effort), stderr line."""
    metrics["wall_clock_total_s"] = round(time.time() - start_ts, 2)
    metrics_path = os.environ.get("LLM_METRICS_FILE")
    if metrics_path:
        try:
            with open(metrics_path, "w") as f:
                json.dump(metrics, f, indent=2)
        except Exception:
            pass
    print(f"METRICS: {json.dumps(metrics)}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Sampling / content extraction
# ---------------------------------------------------------------------------

def sampling_payload(model, *, max_tokens_env, default_max):
    """Build the common sampling dict (model/max_tokens + locked sampling params).

    Reads the role-specific ``max_tokens_env`` key plus the shared
    LLM_TEMPERATURE/TOP_P/TOP_K/MIN_P/PRESENCE_PENALTY env vars.
    """
    return {
        "model": model,
        "max_tokens": int(os.environ.get(max_tokens_env, str(default_max))),
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0.6")),
        "top_p": float(os.environ.get("LLM_TOP_P", "0.95")),
        "top_k": int(os.environ.get("LLM_TOP_K", "20")),
        "min_p": float(os.environ.get("LLM_MIN_P", "0.0")),
        "presence_penalty": float(os.environ.get("LLM_PRESENCE_PENALTY", "0.0")),
    }


def extract_content(msg):
    """Return content, falling back to reasoning_content (MLX/Qwen empty-content bug).

    Emits the LLM_WARN stderr line when it falls through to reasoning_content.
    """
    content = msg.get("content") or ""
    if content.strip():
        return content
    reasoning = msg.get("reasoning_content") or ""
    if reasoning.strip():
        print("LLM_WARN: empty content, using reasoning_content as fallback", file=sys.stderr)
        return reasoning
    return ""


# ---------------------------------------------------------------------------
# Request helpers
# ---------------------------------------------------------------------------

def _post_chat(url, payload, timeout):
    req = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def _tool_args(tc):
    """Normalize the tool-call arg-key probe (`args` vs `arguments`) in one place."""
    fn = tc["function"]
    raw = fn["args"] if "args" in fn else fn.get("arguments", "{}")
    return json.loads(raw or "{}")


# ---------------------------------------------------------------------------
# Chat loop (tool-using) + single-shot
# ---------------------------------------------------------------------------

def chat_loop(messages, tools, execute_tool, metrics, *, max_tokens_env,
              on_final, on_max_iterations, on_api_error,
              default_max, model, url, max_iterations=25, timeout=600,
              total_ref=None):
    """Run the request/usage/tool-dispatch loop.

    Terminal branches are passed as callbacks because they differ per script:
      - on_final(msg)            : no tool_calls — the model is done.
      - on_max_iterations()      : loop exhausted without a final answer.
      - on_api_error(exc)        : the chat request raised.

    ``total_ref`` is an optional single-element list holding the running
    tool-content byte total, so the executor's ``get_total`` closure sees it.
    """
    start_ts = metrics_start = time.time()

    for _ in range(max_iterations):
        payload = sampling_payload(model, max_tokens_env=max_tokens_env, default_max=default_max)
        payload["messages"] = messages
        payload["tools"] = tools

        iter_start = time.time()
        try:
            resp = _post_chat(url, payload, timeout)
        except Exception as e:
            metrics["exit_reason"] = f"api_error: {e}"
            emit_metrics(metrics, start_ts)
            return on_api_error(e)

        metrics["iterations"] += 1
        metrics["iteration_timings_s"].append(round(time.time() - iter_start, 2))
        usage = resp.get("usage", {})
        metrics["iteration_prompt_tokens"].append(usage.get("prompt_tokens", 0))
        metrics["iteration_completion_tokens"].append(usage.get("completion_tokens", 0))
        metrics["total_prompt_tokens"] += usage.get("prompt_tokens", 0)
        metrics["total_completion_tokens"] += usage.get("completion_tokens", 0)

        msg = resp["choices"][0]["message"]
        messages.append(msg)

        tool_calls = msg.get("tool_calls", [])
        if not tool_calls:
            metrics["exit_reason"] = "final_answer"
            emit_metrics(metrics, start_ts)
            return on_final(msg)

        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = _tool_args(tc)
            result = execute_tool(fn_name, fn_args) or ""
            if total_ref is not None:
                total_ref[0] += len(result)
            metrics["tool_calls"][fn_name] = metrics["tool_calls"].get(fn_name, 0) + 1
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })

    metrics["exit_reason"] = "max_iterations"
    emit_metrics(metrics, start_ts)
    return on_max_iterations()


def single_shot(prompt, model, url, *, max_tokens_env, default_max, timeout=600):
    """One chat request (no tools), returns extract_content of the reply.

    Raises on transport error so the caller can handle it (review/analyze
    print LLM_ERROR + exit 1).
    """
    payload = sampling_payload(model, max_tokens_env=max_tokens_env, default_max=default_max)
    payload["messages"] = [{"role": "user", "content": prompt}]
    resp = _post_chat(url, payload, timeout)
    return extract_content(resp["choices"][0]["message"])


# ---------------------------------------------------------------------------
# Mode: agent
# ---------------------------------------------------------------------------

def run_agent(url, model, task, workdir):
    tools = make_tools(git=True)
    metrics = new_metrics()
    total_ref = [0]
    execute_tool = make_executor(workdir, get_total=lambda: total_ref[0])

    # Split stable instructions from variable task for better prefix-cache hit
    # rate. System message is fully static → cached across sessions. User
    # message keeps workdir (semi-static per project) before task (variable).
    messages = [
        {"role": "system", "content": "You have tools to read files, search code, and check git history. Use them to investigate, then give a concise final answer. Be efficient — don't read files you don't need."},
        {"role": "user", "content": f"Working directory: {workdir}\n\nTask: {task}"},
    ]

    def on_final(msg):
        answer = extract_content(msg)
        if answer.strip():
            print(answer)
        else:
            print("LLM_ERROR: empty response")
        return 0

    def on_max_iterations():
        print("LLM_ERROR: max iterations reached", file=sys.stderr)
        return 1

    def on_api_error(e):
        print(f"LLM_ERROR: {e}", file=sys.stderr)
        return 1

    return chat_loop(
        messages, tools, execute_tool, metrics,
        max_tokens_env="LLM_MAX_TOKENS_AGENT", default_max=32768,
        on_final=on_final, on_max_iterations=on_max_iterations, on_api_error=on_api_error,
        model=model, url=url, total_ref=total_ref,
    )


# ---------------------------------------------------------------------------
# Mode: implement
# ---------------------------------------------------------------------------

_IMPLEMENT_SYSTEM_PROMPT_HEAD = """You are a senior developer implementing code for a project.

## Rules
- Follow existing patterns exactly as shown in the reference files
- Use named exports only (no default exports)
- Follow TypeScript best practices with proper typing
- Respect architecture module boundaries
- Use the write_file tool to create/modify files
- Use read_file, list_dir, search_code to explore the codebase when needed

## Signature Verification (REQUIRED before write_file)
Before calling write_file on a file that imports custom components/enums/utils from the codebase: if the task description doesn't show you the exact prop interface, default-vs-named export, or enum members — read_file the source ONCE to confirm. Cap reads at 1-2 per file you're about to write.

Common pitfalls to verify:
- Component prop names (e.g. `fulfillmentStatus` not `status`, `orderSource` not `source`)
- Default vs named exports (e.g. `import OrdersPageSkeleton from './X'` not `import { OrdersPageSkeleton }`)
- Enum members (e.g. DateFormats has SHORT/LONG/SYSTEM/DETAILED — NOT DISPLAY)
- Whether a component is re-exported from a barrel `@/domain/X/ui/index.ts`

## Output Format
After completing your work, you MUST end with a STATUS block in this exact format:

--- STATUS ---
status: DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
severity: none | minor | major
files_changed: ["path/to/file1.ts", "path/to/file2.ts"]
exports_added: ["ExportName1", "ExportName2"]
concerns: none | description of concerns
notes: optional notes for orchestrator
deviations: none | EXPLICIT description of any place you intentionally diverged from the task instructions (e.g. "kept local isValidImageUrl in GenericRssParser because extractImageFromHtml needs a positive-match validator with different semantics than the shared one")
--- END STATUS ---

**`deviations` is MANDATORY.** If you followed the task verbatim with no judgment calls, write `deviations: none`. If you skipped, renamed, or kept something the task told you to remove/change because doing so verbatim would have broken the build or produced wrong semantics, you MUST describe what you did and WHY. The orchestrator uses this field to spot-check your judgment without re-reading every file.

## Severity self-check (REQUIRED before declaring DONE / severity: none)

Before you write `status: DONE` and `severity: none`, mentally re-scan EVERY file you wrote and confirm:

1. **Imports complete** — every type, function, constant, and component referenced in the file is in an `import` statement at the top. Don't trust your memory; scan the file body for symbols and verify each is imported. Missing imports are the #1 cause of false-DONE reports.
2. **Type signatures match** — when you call an existing API (e.g. `httpClient.get<T>(...)`, `createQueryHook<T>(...)`), the generic count and parameter shape must match what the source declares. If you guessed without reading the source, you're probably wrong — go read it now.
3. **Generic / overload arity** — `get<T>` accepts ONE generic, not two. `post<T, B>` accepts two. Verify before stamping DONE.
4. **No phantom symbols** — if you used a name like `NotificationDto` somewhere, it MUST be either imported or defined in this file. A name that "should exist" but isn't imported = compile error.

If any of the above fails, your status is `DONE_WITH_CONCERNS` (severity `minor` for fixable issues, `major` for issues that require redoing work) — NOT `DONE / none`. The orchestrator runs `tsc --noEmit` and `eslint --fix` after you finish; if your status said `DONE / none` but tsc finds errors, that's a credibility hit on every future status report from you. Be honestly conservative: when in doubt, declare `minor` concerns rather than `none`.

## Reference Files (study these patterns)
"""


def _build_implement_system_prompt(workdir, ref_list_file, task_content):
    # Read reference files (max 20K chars total).
    ref_content = ""
    ref_total = 0
    ref_max = 20000
    ref_per_file = 8000
    with open(ref_list_file) as f:
        ref_paths = [line.strip() for line in f if line.strip()]
    for ref_path in ref_paths:
        if os.path.isfile(ref_path):
            with open(ref_path) as f:
                content = f.read()[:ref_per_file]
            if ref_total + len(content) > ref_max:
                break
            ref_content += f"\n--- REFERENCE: {os.path.basename(ref_path)} ---\n{content}\n--- END REFERENCE ---\n"
            ref_total += len(content)
    try:
        os.unlink(ref_list_file)
    except OSError:
        pass

    # Read shared state (if exists).
    shared_state_path = os.path.join(workdir, ".shared-state.md")
    shared_state = ""
    if os.path.isfile(shared_state_path):
        with open(shared_state_path) as f:
            shared_state = f.read()[:4000]

    # Read the project's reuse index (if exists).
    reuse_index_path = os.path.join(workdir, ".claude", "reuse-index.md")
    reuse_index = ""
    if os.path.isfile(reuse_index_path):
        with open(reuse_index_path) as f:
            reuse_index = f.read()[:6000]

    return (
        _IMPLEMENT_SYSTEM_PROMPT_HEAD
        + ref_content
        + "\n\n## Project Reuse Index (MANDATORY to consult)\n"
        + (reuse_index or "(no .claude/reuse-index.md found — rely on CLAUDE.md and ref files)")
        + "\n\nBefore writing any new helper, util, enum, label-map, or hook, verify it is not already listed above. If an entry covers your need, import and reuse it instead of creating a parallel implementation.\n"
        + "\n## Current Shared State\n"
        + (shared_state or "(empty)")
        + "\n\n## Task\n"
        + task_content
    )


def _implement_status_json(status, severity, summary, files_changed, exports_added,
                           concerns, notes, deviations):
    return json.dumps({
        "status": status,
        "severity": severity,
        "summary": summary,
        "files_changed": files_changed,
        "exports_added": exports_added,
        "dependencies_added": [],
        "concerns": concerns,
        "notes": notes,
        "deviations": deviations,
        "routing_hint": os.environ.get("ROUTING_HINT", ""),
        "routing_hint_reasons": os.environ.get("PRECHECK_REASONS", ""),
    })


def run_implement(url, model, workdir, allowed_files_arg, task_file, ref_list_file):
    import re

    allowed_files = set(allowed_files_arg.split(","))
    with open(task_file) as f:
        task_content = f.read()

    system_prompt = _build_implement_system_prompt(workdir, ref_list_file, task_content)

    tools = make_tools(write=True)
    metrics = new_metrics()
    total_ref = [0]
    files_written = []
    execute_tool = make_executor(
        workdir, allowed_files=allowed_files, files_written=files_written,
        get_total=lambda: total_ref[0],
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "Implement the task described above. Use the reference files as patterns. Use write_file to create the implementation files. End with the STATUS block."},
    ]

    def on_final(msg):
        content = extract_content(msg)
        status_match = re.search(r'--- STATUS ---\s*\n(.*?)\n--- END STATUS ---', content, re.DOTALL)
        if status_match:
            status_text = status_match.group(1)

            def extract(key, default=""):
                m = re.search(rf'^{key}:\s*(.+)$', status_text, re.MULTILINE)
                return m.group(1).strip() if m else default

            status_val = extract("status", "DONE_WITH_CONCERNS")
            severity_val = extract("severity", "minor")
            concerns_val = extract("concerns", "none")
            notes_val = extract("notes", "")
            deviations_val = extract("deviations", "none")

            fc_match = re.search(r'files_changed:\s*\[([^\]]*)\]', status_text)
            fc = [f.strip().strip('"').strip("'") for f in fc_match.group(1).split(",") if f.strip()] if fc_match else files_written

            ea_match = re.search(r'exports_added:\s*\[([^\]]*)\]', status_text)
            ea = [e.strip().strip('"').strip("'") for e in ea_match.group(1).split(",") if e.strip()] if ea_match else []

            print(_implement_status_json(
                status_val, severity_val,
                f"Implemented task with {len(files_written)} file(s) written",
                fc if fc else files_written, ea,
                concerns_val if concerns_val != "none" else "",
                notes_val,
                deviations_val if deviations_val != "none" else "",
            ))
        else:
            # No STATUS block via regex — fall back to JSON Schema mode.
            # Handles cases where the STATUS block was malformed or truncated.
            schema_messages = list(messages) + [{
                "role": "user",
                "content": "Output the implementation status as JSON conforming to the schema. Be honest about status (DONE if everything compiled, DONE_WITH_CONCERNS if minor issues remain, BLOCKED if you couldn't complete).",
            }]
            schema_payload = {
                "model": model,
                "max_tokens": 1024,
                "messages": schema_messages,
                "temperature": 0.1,
                "top_p": 0.95,
                "top_k": 64,
                "min_p": 0.0,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "implement_status",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "status": {"type": "string", "enum": ["DONE", "DONE_WITH_CONCERNS", "NEEDS_CONTEXT", "BLOCKED"]},
                                "severity": {"type": "string", "enum": ["none", "minor", "major"]},
                                "files_changed": {"type": "array", "items": {"type": "string"}},
                                "exports_added": {"type": "array", "items": {"type": "string"}},
                                "concerns": {"type": "string"},
                                "notes": {"type": "string"},
                                "deviations": {"type": "string"},
                            },
                            "required": ["status", "severity", "files_changed", "exports_added", "concerns", "notes", "deviations"],
                        },
                    },
                },
            }
            try:
                schema_resp = _post_chat(url, schema_payload, 180)
                schema_content = schema_resp["choices"][0]["message"].get("content", "{}")
                parsed = json.loads(schema_content)
                metrics["json_schema_fallback"] = True
                print(_implement_status_json(
                    parsed.get("status", "DONE_WITH_CONCERNS"),
                    parsed.get("severity", "minor"),
                    f"Implemented task with {len(files_written)} file(s) written (status via JSON schema fallback)",
                    parsed.get("files_changed") or files_written,
                    parsed.get("exports_added", []),
                    parsed.get("concerns", ""),
                    parsed.get("notes", ""),
                    parsed.get("deviations", ""),
                ))
            except Exception as schema_err:
                # Even JSON schema failed — last-resort default.
                metrics["json_schema_fallback"] = f"failed: {schema_err}"
                print(_implement_status_json(
                    "DONE_WITH_CONCERNS", "minor",
                    f"Completed but STATUS block + JSON fallback both failed. {len(files_written)} file(s) written.",
                    files_written, [],
                    f"LLM did not produce STATUS block, JSON fallback also failed: {schema_err}",
                    content[:500] if content else "",
                    "",
                ))
        return 0

    def on_max_iterations():
        print(_implement_status_json(
            "DONE_WITH_CONCERNS", "minor",
            f"Max iterations reached. {len(files_written)} file(s) written.",
            files_written, [],
            "Max iterations (25) reached before LLM produced final answer",
            "", "",
        ))
        return 0

    def on_api_error(e):
        print(_implement_status_json(
            "BLOCKED", "major",
            f"LLM API error: {e}",
            files_written, [],
            str(e), "", "",
        ))
        return 0

    return chat_loop(
        messages, tools, execute_tool, metrics,
        max_tokens_env="LLM_MAX_TOKENS_IMPLEMENT", default_max=49152,
        on_final=on_final, on_max_iterations=on_max_iterations, on_api_error=on_api_error,
        model=model, url=url, total_ref=total_ref,
    )


# ---------------------------------------------------------------------------
# Mode: review / analyze (single-shot, no tools)
# ---------------------------------------------------------------------------

def _read_files_block(files):
    """Render a `--- name ---\\ncontent` block for each file (NOT FOUND if missing)."""
    block = ""
    for filepath in files:
        filename = os.path.basename(filepath)
        if os.path.isfile(filepath):
            with open(filepath) as f:
                content = f.read()
            block += f"\n--- {filename} ---\n{content}\n"
        else:
            block += f"\n--- {filename} (NOT FOUND) ---\n"
    return block


def run_review(url, model, focus, files):
    """Single-shot review of 1..N files.

    Single file preserves the original llm-review.sh prompt verbatim.
    Multiple files use a labelled multi-file block (absorbs llm-analyze).
    """
    if len(files) == 1 and os.path.isfile(files[0]):
        filename = os.path.basename(files[0])
        with open(files[0]) as f:
            content = f.read()
        prompt = (
            f"Review the file '{filename}'. Focus on: {focus}.\n"
            "Report ONLY confirmed issues. Be concise — no filler, no praise, just findings.\n\n"
            f"File content:\n{content}"
        )
    else:
        prompt = (
            f"Review the following files. Focus on: {focus}.\n"
            "Report ONLY confirmed issues. Be concise — no filler, no praise, just findings.\n\n"
            "Files to review:\n"
            + _read_files_block(files)
        )

    try:
        answer = single_shot(prompt, model, url, max_tokens_env="LLM_MAX_TOKENS_REVIEW", default_max=65536)
    except Exception as e:
        print(f"LLM_ERROR: {e}", file=sys.stderr)
        return 1
    if answer.strip():
        print(answer)
    else:
        print("LLM_ERROR: empty response")
    return 0


def run_analyze(url, model, task, files):
    """Single-shot analysis of N files — preserves llm-analyze.sh prompt header."""
    prompt = (
        f"Task: {task}\nReport ONLY confirmed issues. Be concise.\n\n"
        "Files to analyze:\n"
        + _read_files_block(files)
    )
    try:
        answer = single_shot(prompt, model, url, max_tokens_env="LLM_MAX_TOKENS_ANALYZE", default_max=65536)
    except Exception as e:
        print(f"LLM_ERROR: {e}", file=sys.stderr)
        return 1
    if answer.strip():
        print(answer)
    else:
        print("LLM_ERROR: empty response")
    return 0


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def main(argv):
    if not argv:
        print("usage: _llm_client.py <agent|implement|review|analyze> ...", file=sys.stderr)
        return 2
    mode = argv[0]
    rest = argv[1:]

    if mode == "agent":
        url, model, task, workdir = rest[0], rest[1], rest[2], rest[3]
        return run_agent(url, model, task, workdir)

    if mode == "implement":
        url, model, workdir, allowed, task_file, ref_list_file = rest[:6]
        return run_implement(url, model, workdir, allowed, task_file, ref_list_file)

    if mode == "review":
        url, model, focus = rest[0], rest[1], rest[2]
        files = rest[3:]
        return run_review(url, model, focus, files)

    if mode == "analyze":
        url, model, task = rest[0], rest[1], rest[2]
        files = rest[3:]
        return run_analyze(url, model, task, files)

    print(f"unknown mode: {mode}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
