#!/usr/bin/env python3
"""The single entry point of every Kairo hook (declared in the plugin's hooks/hooks.json).

    kairo_hook.py pre-tool      PreToolUse  Read | Grep | Glob | Bash | PowerShell | Smart Connections
                                            get_note, search_by_text, search_similar
    kairo_hook.py post-write    PostToolUse Write | Edit | MultiEdit | NotebookEdit
    kairo_hook.py post-shell    PostToolUse Bash | PowerShell
    kairo_hook.py session-end   SessionEnd
    kairo_hook.py subagent-stop SubagentStop

Reads the hook's JSON on stdin and routes it:

  pre-tool     send_guard: refuse to read or name `send: never` notes and the
               model-written reading notes; data_guard: no agent reaches a
               `sensitive: true` dataset (Projects/*/Datos/registro.json) or
               Projects/*/Avisos/ (an unreadable registry refuses every call);
               isolation: hold isolated agents to
               their packet and keep paper text (notes, cards, kept bytes,
               transcripts, search material with abstracts) out of the main
               thread (exit 2 blocks the tool).
  post-write   first, private material (key blocks, API keys, tokens, credential
               URLs) in the written file is replaced in place by its fingerprint
               (redact.py), except under Papers/; then, by the written path,
               each step inside its own time budget
               (all of them inside hooks.json's 90 s; a step that runs out of
               time is logged as `timeout` and said in a systemMessage) —
                 Papers/**              Smart Connections re-index + SOTA staleness check
                 Projects/*/Hipotesis/  _digest.md + _ledger.md
                 Projects/*/Claims/     _ledger.md
  post-shell   Bitácora: log a `git commit` the shell call just made (not under
               KAIRO_PROFILE=literatura: the notebook serves the programme).
  session-end  keep the transcript of a session that wrote research notes
               (KAIRO_CAPTURE_TRANSCRIPTS=off: never), and once a day prune
               packets and stored replies older than 90 days (isolation.py prune).
  subagent-stop  keep an isolated agent's final answer (screener, fresh-verifier,
               …) tied to the packet it read, so the script that records its
               verdict can check the orchestrator saved it unchanged. Works in
               any folder: the store is outside the vault.

The vault is found, in order, from:
  - the written or read path (the nearest ancestor holding both Papers/ and
    Projects/);
  - `$CLAUDE_PROJECT_DIR` or the session cwd, or its `vault/` subfolder;
  - `$KAIRO_VAULT`.
Outside a Kairo vault every subcommand is a silent no-op, so the plugin's
hooks cost nothing in unrelated sessions. No absolute path is configured
anywhere: scripts are found next to this file (`${CLAUDE_PLUGIN_ROOT}`), and
the Smart Connections re-indexer is found through the vault's own `.mcp.json`.

Every routed action appends one line to `~/.kairo/hook-events.jsonl`
(`KAIRO_STATE_DIR` overrides the folder): time, event, action, vault and
outcome. That is how you can see that a hook actually fired. Nothing from a
note is written there, only paths relative to the vault.

A failing action never breaks the session: everything but a guard's refusal
exits 0 and logs the error. The PreToolUse guards fail closed inside a vault:
when send_guard or the main-thread paper check raises, or the hook input cannot
be parsed, the tool call is refused (exit 2) with a one-line reason and the
error goes to hook-events; outside a vault they stay a no-op. send_guard's scan
for `send: never` notes is cached in `<state dir>/send-guard-cache/` (by each
note's mtime and size), so a shell call in a large vault stays well inside the
hook's 30 s. Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS / "security"))

TOOL = "kairo/kairo_hook@1.6.0"


# --------------------------------------------------------------------------
# Where things are
# --------------------------------------------------------------------------

def is_vault(p: Path) -> bool:
    return (p / "Papers").is_dir() and (p / "Projects").is_dir()


def vault_from_path(p: Path) -> Path | None:
    for cand in [p, *p.parents]:
        if is_vault(cand):
            return cand
    return None


def find_vault(payload: dict, path: str | None = None) -> Path | None:
    if path:
        base = Path(payload.get("cwd") or os.getcwd())
        pp = Path(path)
        v = vault_from_path(pp if pp.is_absolute() else base / pp)
        if v:
            return v
    for root in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        if root:
            for cand in (Path(root), Path(root) / "vault"):
                if is_vault(cand):
                    return cand.resolve()
    env = os.environ.get("KAIRO_VAULT")
    if env and is_vault(Path(env)):
        return Path(env).resolve()
    return None


def state_dir() -> Path:
    return Path(os.environ.get("KAIRO_STATE_DIR") or Path.home() / ".kairo")


LOG_MAX_BYTES = 1_000_000
ALLOWED_EVERY_S = 60


def record(event: str, action: str, vault: Path | None, outcome: str, detail: str = "") -> None:
    try:
        d = state_dir()
        d.mkdir(parents=True, exist_ok=True)
        log = d / "hook-events.jsonl"
        if outcome == "allowed":  # the hot path: prove it fires, at most once a minute
            mark = d / "pre-tool.last"
            if mark.exists() and time.time() - mark.stat().st_mtime < ALLOWED_EVERY_S:
                return
            mark.touch()
        if log.exists() and log.stat().st_size > LOG_MAX_BYTES:
            log.replace(d / "hook-events.1.jsonl")
        line = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event, "action": action,
                "vault": str(vault) if vault else None, "outcome": outcome, "tool": TOOL}
        if detail:
            line["detail"] = detail[:300]
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def run_script(rel: str, args: list[str], payload: dict, timeout: int = 60) -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(SCRIPTS / rel), *args], input=json.dumps(payload).encode("utf-8"),
                       capture_output=True, timeout=timeout,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = (r.stdout + r.stderr).decode("utf-8", errors="replace").strip()
    return r.returncode, out


def smart_connections_reindexer(vault: Path) -> Path | None:
    """cli-reindex.js next to the smart-connections server the vault's .mcp.json runs."""
    for cfg in (vault / ".mcp.json", vault.parent / ".mcp.json"):
        try:
            servers = json.loads(cfg.read_text(encoding="utf-8")).get("mcpServers", {})
        except (OSError, ValueError):
            continue
        sc = servers.get("smart-connections") or {}
        for a in sc.get("args") or []:
            if str(a).endswith(".js"):
                cand = Path(a).parent / "cli-reindex.js"
                if cand.is_file():
                    return cand
    return None


def rel(p: Path, vault: Path) -> str:
    try:
        return p.resolve().relative_to(vault.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


# --------------------------------------------------------------------------
# Events
# --------------------------------------------------------------------------

def pre_tool(payload: dict) -> int:
    import isolation
    import send_guard
    tin = payload.get("tool_input") or {}
    vault = find_vault(payload, tin.get("file_path") or tin.get("notebook_path") or tin.get("path") or tin.get("notePath"))
    tool = str(payload.get("tool_name") or "")
    # isolated agents (fresh-verifier, screener, …) read their packet and nothing else — fail closed
    try:
        applies, reason, receipt = isolation.check_isolated(payload)
    except Exception as exc:
        applies = isolation.agent_name(payload) in isolation.ISOLATED_AGENTS
        reason, receipt = f"comprobación de aislamiento fallida ({exc!r})", None
    if applies:
        if reason:
            record("PreToolUse", "isolation", vault, "blocked", f"{isolation.agent_name(payload)} {tool}")
            print(f"Kairo: {reason}", file=sys.stderr)
            return 2
        try:
            isolation.record_receipt(receipt)
        except OSError as exc:
            print(f"Kairo: no se pudo registrar la lectura del paquete ({exc!r})", file=sys.stderr)
            return 2
        record("PreToolUse", "isolated_read", vault, "ok", f"{receipt['agent_type']} {receipt['sha256']}")
        return 0
    # Outside a vault only the path-based checks (Read, Grep) make sense; the
    # shell check scans the vault for flagged notes and needs one.
    if vault is None and tool in ("Bash", "PowerShell"):
        return 0
    send_guard.CACHE_DIR = state_dir() / "send-guard-cache"
    try:
        reason = send_guard.decide(payload, vault)
    except Exception as exc:  # inside a vault a guard that cannot decide refuses
        if vault is None:
            return 0
        record("PreToolUse", "send_guard", vault, "error", repr(exc))
        print(f"Kairo: send_guard falló ({type(exc).__name__}); bloqueado por precaución — "
              f"detalle en {state_dir() / 'hook-events.jsonl'}", file=sys.stderr)
        return 2
    if reason:
        record("PreToolUse", "send_guard", vault, "blocked", tool)
        print(f"send_guard (Kairo): {reason}", file=sys.stderr)
        return 2
    # sensitive datasets (Projects/*/Datos/registro.json) and Projects/*/Avisos/: no agent reads them
    if vault is not None:
        try:
            import data_guard
            reason = data_guard.decide(payload, vault)
        except Exception as exc:  # inside a vault a guard that cannot decide refuses
            record("PreToolUse", "data_guard", vault, "error", repr(exc))
            print(f"Kairo: data_guard falló ({type(exc).__name__}); bloqueado por precaución — "
                  f"detalle en {state_dir() / 'hook-events.jsonl'}", file=sys.stderr)
            return 2
        if reason:
            record("PreToolUse", "data_guard", vault, "blocked", tool)
            print(f"data_guard (Kairo): {reason}", file=sys.stderr)
            return 2
    try:
        reason = isolation.main_paper_read(payload, vault)
    except Exception as exc:  # inside a vault: fail closed, as send_guard
        if vault is None:
            return 0
        record("PreToolUse", "main_paper_read", vault, "error", repr(exc))
        print(f"Kairo: la comprobación de lectura de papers falló ({type(exc).__name__}); bloqueado por "
              f"precaución — detalle en {state_dir() / 'hook-events.jsonl'}", file=sys.stderr)
        return 2
    if reason:
        record("PreToolUse", "main_paper_read", vault, "blocked", tool)
        print(f"Kairo: {reason}", file=sys.stderr)
        return 2
    if vault is not None:
        record("PreToolUse", "send_guard", vault, "allowed", tool)
    return 0


# hooks.json gives post-write 90 s; every step together must finish before that,
# or Claude Code kills the hook and nothing says which step was lost.
POST_WRITE_BUDGET_S = 80
STEP_BUDGET_S = {"sota_staleness": 20, "digest": 25, "ledger": 30, "reindex": 25}


def redact_written(path: Path, vault: Path) -> None:
    """Private material an agent wrote into a vault file is replaced in place by its
    fingerprint (redact.py). Papers/ is third-party text checked verbatim elsewhere and
    is left alone; symlinks, binaries and files over 5 MB too. A dot-file or a file in
    a dot-folder at the vault's root (.obsidian/, .env, .mcp.json, .claude/) is
    configuration: it is not rewritten, and stderr says to remove the material by
    hand. Never raises; the event names the
    file and the count, never the material."""
    try:
        if path.is_symlink():           # never replace a link (nor write through it)
            return
        try:
            r = path.resolve().relative_to(vault.resolve()).as_posix()
        except ValueError:
            return                      # not inside the vault
        if os.path.normcase(r.split("/")[0]) == os.path.normcase("Papers") or not path.is_file():
            return
        import redact
        if redact.is_root_config(r):    # configuration is never rewritten: say so instead
            text = redact.decode_text(path.read_bytes()) if path.stat().st_size <= redact.MAX_FILE_BYTES else None
            if text is not None and redact.has_secret(text):
                record("PostToolUse", "redact", vault, "config", r)
                print(f"Kairo: {redact.config_notice(r)}", file=sys.stderr)
            return
        n = redact.redact_file(path)
        if n:
            record("PostToolUse", "redact", vault, "redacted", f"{r} {n} hallazgos")
            print(f"Kairo: material privado redactado en {r} ({n} hallazgos).", file=sys.stderr)
    except Exception as exc:
        record("PostToolUse", "redact", vault, "error", f"{type(exc).__name__}")


def post_write(payload: dict) -> int:
    tin = payload.get("tool_input") or {}
    fp = tin.get("file_path") or tin.get("notebook_path")
    if not fp:
        return 0
    vault = find_vault(payload, fp)
    if vault is None:
        return 0
    start = time.monotonic()
    path = Path(fp) if Path(fp).is_absolute() else Path(payload.get("cwd") or os.getcwd()) / fp
    # first, so the derived views below (digest, ledger, index) never copy the material
    redact_written(path, vault)
    r = rel(path, vault)
    parts = r.split("/")
    actions: list[tuple[str, str, list[str]]] = []
    if parts[0] == "Papers":
        actions.append(("sota_staleness", "hooks/check_sota_staleness.py", []))
    if len(parts) >= 4 and parts[0] == "Projects" and parts[2] == "Hipotesis":
        actions.append(("digest", "hooks/regen_digest.py", []))
    if len(parts) >= 4 and parts[0] == "Projects" and parts[2] in ("Hipotesis", "Claims"):
        actions.append(("ledger", "ledger/build_graph.py", ["--hook"]))
    forwarded = {**payload, "tool_input": {**tin, "file_path": str(path)}}
    answer: dict = {}            # one JSON answer on stdout (additionalContext, systemMessage)
    late: list[str] = []         # steps that ran out of time

    def budget(name: str) -> int:
        left = POST_WRITE_BUDGET_S - (time.monotonic() - start)
        return int(min(STEP_BUDGET_S[name], left))

    def out_of_time(name: str, why: str) -> None:
        late.append(name)
        record("PostToolUse", name, vault, "timeout", f"{r} {why}")

    for name, script, args in actions:
        t = budget(name)
        if t < 1:
            out_of_time(name, "sin tiempo dentro del hook")
            continue
        try:
            code, out = run_script(script, args, forwarded, timeout=t)
            record("PostToolUse", name, vault, "ok" if code == 0 else f"exit {code}", r)
            if out and name == "sota_staleness" and out.startswith("{"):
                try:
                    answer = json.loads(out)  # additionalContext for the model
                except ValueError:
                    print(out, file=sys.stderr)
            elif out:
                print(out, file=sys.stderr)
        except subprocess.TimeoutExpired:
            out_of_time(name, f"más de {t} s")
        except Exception as exc:
            record("PostToolUse", name, vault, "error", repr(exc))
    if parts[0] == "Papers":
        js = smart_connections_reindexer(vault)
        t = budget("reindex")
        if js is None:
            record("PostToolUse", "reindex", vault, "skipped", "no smart-connections server in .mcp.json")
        elif t < 1:
            out_of_time("reindex", "sin tiempo dentro del hook")
        else:
            try:
                p = subprocess.run(["node", str(js), "--path", "Papers/", "--vault", str(vault)],
                                   capture_output=True, timeout=t)
                record("PostToolUse", "reindex", vault, "ok" if p.returncode == 0 else f"exit {p.returncode}", r)
            except subprocess.TimeoutExpired:
                out_of_time("reindex", f"más de {t} s")
            except (OSError, subprocess.SubprocessError) as exc:
                record("PostToolUse", "reindex", vault, "error", repr(exc))
    if late:
        msg = (f"Kairo: tras escribir {r} no terminó a tiempo: {', '.join(late)} (vistas derivadas sin "
               "actualizar; vuelve a guardar la nota o ejecuta el script a mano).")
        print(msg, file=sys.stderr)
        answer["systemMessage"] = (str(answer.get("systemMessage") or "") + " " + msg).strip()
    if answer:
        print(json.dumps(answer, ensure_ascii=False))
    return 0


def post_shell(payload: dict) -> int:
    cmd = str((payload.get("tool_input") or {}).get("command") or "")
    if "commit" not in cmd:  # cheap prefilter; commit_hook decides for real
        return 0
    if (os.environ.get("KAIRO_PROFILE") or "").strip().lower() == "literatura":
        return 0             # the lab notebook serves the research programme, not the literature profile
    vault = find_vault(payload)
    if vault is None:
        return 0
    try:
        code, out = run_script("bitacora/commit_hook.py", ["--vault", str(vault)], payload)
        record("PostToolUse", "bitacora_commit", vault, "ok" if code == 0 else f"exit {code}", out[:200])
        if out:
            print(out, file=sys.stderr)
    except Exception as exc:
        record("PostToolUse", "bitacora_commit", vault, "error", repr(exc))
    return 0


PRUNE_EVERY_S = 86400


def prune_state() -> None:
    """Best effort, at most once a day: delete packets and stored replies older
    than isolation.PRUNE_DAYS. Never raises; nothing when Kairo never stored any."""
    try:
        import isolation
        d = state_dir()
        if not (isolation.packets_dir().is_dir() or isolation.replies_dir().is_dir()):
            return
        mark = d / "prune.last"
        if mark.exists() and time.time() - mark.stat().st_mtime < PRUNE_EVERY_S:
            return
        mark.touch()
        got = isolation.prune(isolation.PRUNE_DAYS)
        if got["deleted"]:
            record("SessionEnd", "prune", None, "ok", f"{got['deleted']} borrados")
    except Exception as exc:
        record("SessionEnd", "prune", None, "error", repr(exc))


def session_end(payload: dict) -> int:
    prune_state()
    vault = find_vault(payload)
    if vault is None:
        return 0
    try:
        code, out = run_script("traces/session_capture.py", ["--vault", str(vault)], payload, timeout=120)
        record("SessionEnd", "session_capture", vault, "ok" if code == 0 else f"exit {code}", out[:200])
    except Exception as exc:
        record("SessionEnd", "session_capture", vault, "error", repr(exc))
    return 0


def subagent_stop(payload: dict) -> int:
    import isolation
    if isolation.agent_name(payload) not in isolation.ISOLATED_AGENTS | isolation.STORED_REPLY_AGENTS:
        return 0
    try:
        rec = isolation.capture_reply(payload)
        record("SubagentStop", "agent_reply", find_vault(payload), "ok" if rec else "empty",
               f"{isolation.agent_name(payload)} {(rec or {}).get('reply_sha256', '')}")
    except Exception as exc:
        record("SubagentStop", "agent_reply", None, "error", repr(exc))
    return 0


EVENTS = {"pre-tool": pre_tool, "post-write": post_write, "post-shell": post_shell, "session-end": session_end,
          "subagent-stop": subagent_stop}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in EVENTS:
        print(f"usage: kairo_hook.py {{{'|'.join(EVENTS)}}}", file=sys.stderr)
        return 0
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if not isinstance(payload, dict):
            raise ValueError(f"hook input is a {type(payload).__name__}, not an object")
    except (ValueError, UnicodeDecodeError) as exc:
        # The guards cannot tell who asks for what: inside a vault a PreToolUse
        # call is refused (an isolated agent's included), elsewhere nothing happens.
        vault = find_vault({"cwd": os.getcwd()}) if argv[0] == "pre-tool" else None
        if vault is None:
            return 0
        record("PreToolUse", "hook_input", vault, "error", repr(exc))
        print("Kairo: la entrada del hook no se pudo leer; bloqueado por precaución dentro del vault.",
              file=sys.stderr)
        return 2
    return EVENTS[argv[0]](payload)


if __name__ == "__main__":
    sys.exit(main())
