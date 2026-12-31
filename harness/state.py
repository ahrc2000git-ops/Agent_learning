"""Run folders, local Workspace configuration, git hygiene, and trace logging."""

import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_WORKSPACES_CONFIG = Path("workspaces.json")


def load_workspaces(config_path=DEFAULT_WORKSPACES_CONFIG) -> list[str]:
    """Load saved target Workspace paths from local JSON config."""
    path = Path(config_path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("workspaces", [])
    elif isinstance(data, list):
        items = data
    else:
        items = []
    return [str(p) for p in items if isinstance(p, str) and p.strip()]


def save_workspaces(paths: list[str], config_path=DEFAULT_WORKSPACES_CONFIG) -> Path:
    """Persist target Workspace paths to local JSON config."""
    seen = []
    for raw in paths:
        resolved = str(Path(raw).expanduser().resolve())
        if resolved not in seen:
            seen.append(resolved)
    path = Path(config_path)
    path.write_text(json.dumps({"workspaces": seen}, indent=2) + "\n", encoding="utf-8")
    return path


def select_workspace(explicit_workspace=None, *, config_path=DEFAULT_WORKSPACES_CONFIG, prompt_fn=input) -> Path:
    """Resolve the target Workspace from CLI flag or interactive local config."""
    if explicit_workspace:
        return Path(explicit_workspace).expanduser().resolve()

    saved = load_workspaces(config_path)
    if not saved:
        print("No target Workspace folders configured yet.")
        entered = []
        while True:
            label = "Enter a target repo/output folder path" if not entered else "Add another folder path (or press Enter to finish)"
            raw = prompt_fn(f"{label}: ").strip()
            if not raw:
                if entered:
                    break
                print("Please provide at least one Workspace folder path.")
                continue
            resolved = str(Path(raw).expanduser().resolve())
            if resolved not in entered:
                entered.append(resolved)
        save_workspaces(entered, config_path)
        saved = entered

    if len(saved) == 1:
        choice = prompt_fn(f"Use Workspace {saved[0]}? [Y/n or enter path]: ").strip()
        if not choice or choice.lower() in ("y", "yes"):
            return Path(saved[0])
        if choice.lower() in ("n", "no"):
            new_raw = prompt_fn("Enter Workspace path: ").strip()
        else:
            new_raw = choice
        resolved = str(Path(new_raw).expanduser().resolve())
        save_workspaces(saved + [resolved], config_path)
        return Path(resolved)

    print("Saved Workspaces:")
    for idx, folder in enumerate(saved, start=1):
        print(f"  {idx}. {folder}")
    while True:
        choice = prompt_fn("Select Workspace number (or enter a new path): ").strip()
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(saved):
                return Path(saved[index])
            print(f"Choose a number between 1 and {len(saved)}.")
            continue
        if choice:
            resolved = str(Path(choice).expanduser().resolve())
            save_workspaces(saved + [resolved], config_path)
            return Path(resolved)


def is_git_repo(workspace: Path) -> bool:
    """Return True if workspace sits inside a non-ignored git working tree."""
    proc = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=workspace,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or proc.stdout.strip() != "true":
        return False
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "."],
        cwd=workspace,
        capture_output=True,
        text=True,
    )
    return ignored.returncode != 0


def git_status_porcelain(workspace: Path) -> list[str]:
    """Return non-empty `git status --porcelain` lines for workspace."""
    if not is_git_repo(workspace):
        return []
    proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=workspace,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def check_workspace_clean(workspace: Path, *, prompt_fn=input) -> bool:
    """Warn if target git Workspace has uncommitted changes; confirm before proceeding."""
    dirty = git_status_porcelain(workspace)
    if not dirty:
        return True
    print(f"WARNING: Target Workspace {workspace} has {len(dirty)} uncommitted change(s):")
    for line in dirty[:10]:
        print(f"  {line}")
    if len(dirty) > 10:
        print(f"  ... and {len(dirty) - 10} more")
    answer = prompt_fn("Continue on the currently checked-out branch anyway? [y/N] ").strip().lower()
    return answer in ("y", "yes")


def git_stage_changes(workspace: Path, paths: list[str] | None = None) -> list[str]:
    """Stage modified files in the target Workspace without committing or pushing."""
    if not is_git_repo(workspace):
        return []
    if paths:
        unique_paths = sorted({str(Path(p)) for p in paths})
        existing = [p for p in unique_paths if (workspace / p).exists()]
        if not existing:
            return []
        subprocess.run(["git", "add", "--", *existing], cwd=workspace, check=True, capture_output=True, text=True)
        return existing

    dirty = git_status_porcelain(workspace)
    if not dirty:
        return []
    subprocess.run(["git", "add", "-A"], cwd=workspace, check=True, capture_output=True, text=True)
    return [line[3:].strip() for line in dirty if len(line) > 3]


class RunState:
    """One Harness Run: owns the run artifact folder, Workspace reference, and trace log."""

    def __init__(self, ticket, root="runs", workspace=None, ticket_id=None):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.run_id = f"{stamp}-{uuid.uuid4().hex[:6]}"
        self.dir = (Path(root) / self.run_id).resolve()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.workspace = Path(workspace).expanduser().resolve() if workspace else (self.dir / "workspace").resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.ticket = ticket
        self.ticket_id = ticket_id
        self.trace_path = self.dir / "trace.jsonl"
        self.save("ticket.txt", ticket)

    def trace(self, kind, **fields):
        entry = {"ts": time.time(), "kind": kind, **fields}
        with self.trace_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str) + "\n")

    def save(self, name, content):
        if isinstance(content, (dict, list)):
            content = json.dumps(content, indent=2, default=str)
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def read_artifact(self, name):
        target = (self.dir / name).resolve()
        if not target.is_relative_to(self.dir):
            raise ValueError(f"artifact path escapes run folder: {name}")
        if not target.exists():
            raise FileNotFoundError(f"artifact not found: {name}")
        return target.read_text(encoding="utf-8")

    def list_artifacts(self):
        return sorted(
            str(p.relative_to(self.dir))
            for p in self.dir.rglob("*")
            if p.is_file() and not p.is_relative_to(self.dir / "workspace")
        )

    def read_trace(self):
        if not self.trace_path.exists():
            return []
        return [json.loads(line) for line in self.trace_path.read_text(encoding="utf-8").splitlines()]

    def write_summary(self, status, *, staged_files=None):
        """Deterministic summary report over the Run trace."""
        entries = self.read_trace()
        model_calls = [e for e in entries if e["kind"] == "model_call"]
        tool_calls = [e for e in entries if e["kind"] == "tool_call"]
        tokens = sum((e.get("usage") or {}).get("total_tokens") or 0 for e in model_calls)
        per_agent = {}
        for e in model_calls + tool_calls:
            per_agent.setdefault(e["agent"], {"model_calls": 0, "tool_calls": 0})
            key = "model_calls" if e["kind"] == "model_call" else "tool_calls"
            per_agent[e["agent"]][key] += 1

        first_line = self.ticket.splitlines()[0] if self.ticket else ""
        lines = [
            f"# Run {self.run_id}",
            "",
            f"- Status: **{status}**",
            f"- Ticket ID: {self.ticket_id or '(local/demo)'}",
            f"- Ticket: {first_line}",
            f"- Workspace: {self.workspace}",
            f"- Model calls: {len(model_calls)}",
            f"- Tool calls: {len(tool_calls)}",
            f"- Total tokens: {tokens}",
        ]
        if staged_files:
            lines += ["", "## Staged files (uncommitted)"] + [f"- `{p}`" for p in staged_files]

        lines += ["", "## Per agent"]
        for agent, counts in per_agent.items():
            lines.append(f"- {agent}: {counts['model_calls']} model calls, {counts['tool_calls']} tool calls")

        artifacts = self.list_artifacts()
        lines += ["", "## Artifacts"] + [f"- `{name}`" for name in artifacts]
        self.save("summary.md", "\n".join(lines) + "\n")
