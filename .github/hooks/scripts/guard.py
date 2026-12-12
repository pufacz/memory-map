"""Copilot preToolUse policy. Emit one decision and never log raw arguments."""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TESTS = {
    "make e2e",
    "uv run --directory api pytest",
    "uv run --directory media pytest",
    "npm --prefix web run check",
    "uv run pytest",
    "npm run check",
}
COMMANDS = TESTS | {
    "make check",
    "make fixtures",
    "git status --short",
    "python scripts/gp.py check",
    "python scripts/gp.py report",
    "npm ci --prefix web",
    "uv sync --locked --directory api",
    "uv sync --locked --directory media",
}
SHELL = {"bash", "shell", "powershell", "execute"}
READ = {"view", "read", "read_file", "grep", "glob", "search", "list_dir"}
WRITE = {
    "edit",
    "create",
    "write",
    "str_replace",
    "str_replace_editor",
    "create_file",
    "replace_string_in_file",
    "insert_edit_into_file",
    "multiedit",
    "notebookedit",
}
PRIVATE = re.compile(
    r"(^|/)(?:\.env[^/]*|local-photos|\.ssh|\.git|\.aws|\.gnupg|"
    r"id_(?:rsa|dsa|ecdsa|ed25519)[^/]*|[^/]*\.(?:pem|key|p12|pfx|ppk))(/|$)",
    re.I,
)


def relative(value, cwd):
    if not isinstance(value, (str, Path)) or not str(value).strip():
        return None
    path = cwd / str(value).replace("\\", "/")
    try:
        raw = path.relative_to(ROOT).as_posix()
        resolved = path.resolve().relative_to(ROOT).as_posix()
    except (OSError, ValueError):
        return None
    if (
        PRIVATE.search(raw)
        or PRIVATE.search(resolved)
        or ":" in raw
        or ".." in path.parts
    ):
        return None
    return resolved.lower()


def decide(event):
    tool = event["toolName"].lower()
    args = event["toolArgs"]
    if isinstance(args, str):
        args = json.loads(args)
    if not isinstance(args, dict):
        return "Invalid arguments"
    role = os.getenv("GP_AGENT") or event.get("agentName") or event.get("agent_type")
    cwd = Path(event.get("cwd") or ROOT).resolve()
    if relative(cwd, ROOT) is None:
        return "Outside workspace"
    if role == "security-reviewer" and tool not in READ:
        return "Read-only reviewer"
    if tool in SHELL:
        if any(
            key in args
            for key in ("env", "cwd", "workingDirectory", "working_directory")
        ):
            return "Use the repository working directory"
        commands = TESTS if role == "test-writer" else COMMANDS
        if args.get("command", "").strip() not in commands:
            return "Use a documented check or locked package install"
        return None
    if tool not in READ | WRITE:
        return "Tool outside policy"
    paths = [
        relative(args[k], cwd)
        for k in ("path", "filePath", "file_path", "filename", "directory")
        if k in args
    ]
    if None in paths:
        return "Private or outside workspace"
    if tool in READ:
        if tool in {"glob", "grep", "search"}:
            if not paths or any(
                p.split("/")[0] not in {"api", "web", "media", "scripts", ".github"}
                for p in paths
            ):
                return "Scope search to a source directory"
            for key in ("glob", "include", "pattern"):
                if key in args and (
                    PRIVATE.search(str(args[key]).replace("\\", "/"))
                    or ".." in str(args[key])
                ):
                    return "Private search"
        elif not paths:
            return "Missing read path"
        return None
    if len(paths) != 1 or not paths[0] or paths[0] == ".":
        return "Require one explicit destination"
    name = paths[0]
    state = json.loads((ROOT / ".golden-path.json").read_text(encoding="utf-8"))
    fixed = {path.lower() for path in state["fixed"]}
    if (
        name in fixed
        or name == ".golden-path.json"
        or name.startswith(".github/hooks/")
    ):
        return "Managed file"
    if role == "test-writer" and not any(
        name.startswith(f"{area}/tests/") for area in state["areas"]
    ):
        return "Tests only"
    return None


def main():
    tool = "unknown"
    try:
        event = json.load(sys.stdin)
        tool = event["toolName"].lower()
        reason = decide(event)
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        reason = "Invalid event or missing policy"
    logs = ROOT / ".github/hooks/logs"
    audit = logs / "audit.jsonl"
    if audit.resolve() != audit:
        raise ValueError("Invalid audit location")
    logs.mkdir(exist_ok=True)
    record = {
        "time": datetime.now(timezone.utc).isoformat(),
        "tool": tool if tool in SHELL | READ | WRITE else "other",
        "decision": "deny" if reason else "continue",
        "reason": reason,
    }
    with audit.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")
    print(
        json.dumps(
            {"permissionDecision": "deny", "permissionDecisionReason": reason}
            if reason
            else {}
        )
    )


if __name__ == "__main__":
    main()
