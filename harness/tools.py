"""Tool registry: multi-language Workspace tools, guardrails, Run artifacts, and ClickUp."""

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from .clickup import CLICKUP_BASE

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "out",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".angular",
    "coverage",
    ".idea",
    ".vscode",
}

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "e2e"}
_TEST_FILE_RE = re.compile(
    r"(^test_.*\.py$|_test\.(py|go|rs|rb|ts|tsx|js|jsx)$|\.(test|spec)\.[A-Za-z0-9]+$|_spec\.[A-Za-z0-9]+$|Tests?\.(java|kt|cs|swift)$)",
    re.IGNORECASE,
)

HOLDOUT_ARTIFACTS = {"eval-rubric.md"}
HOLDOUT_ROLES = {"tester", "coder"}

_APPROVAL_COMMAND_PATTERNS = [
    re.compile(r"\bgit\s+push\b", re.IGNORECASE),
    re.compile(r"\bgit\s+commit\b", re.IGNORECASE),
    re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
    re.compile(r"\bgit\s+clean\b", re.IGNORECASE),
    re.compile(r"\brm\s+-[A-Za-z]*r[A-Za-z]*f\b|\brm\s+-[A-Za-z]*f[A-Za-z]*r\b", re.IGNORECASE),
]


def is_test_path(rel_path: str) -> bool:
    """Return True if a Workspace-relative path looks like a test file."""
    path = Path(rel_path)
    parts = {part.lower() for part in path.parts[:-1]}
    if parts & TEST_DIR_NAMES:
        return True
    return bool(_TEST_FILE_RE.search(path.name))


def command_needs_approval(args: dict) -> bool:
    """Auto-approve routine local dev/test commands; gate external/destructive commands."""
    cmd = (args or {}).get("command") or ""
    return any(pattern.search(cmd) for pattern in _APPROVAL_COMMAND_PATTERNS)


@dataclass
class WorkspaceGuard:
    """Tracks files touched per role during a Run and protects test files from Coder."""

    tester_files: set = field(default_factory=set)
    coder_files: set = field(default_factory=set)
    all_modified: set = field(default_factory=set)

    @staticmethod
    def _norm(rel_path: str) -> str:
        return Path(rel_path).as_posix().lstrip("./")

    def is_protected_from_coder(self, rel_path: str) -> bool:
        norm = self._norm(rel_path)
        return norm in self.tester_files or is_test_path(norm)

    def record_write(self, role_name: str | None, rel_path: str):
        norm = self._norm(rel_path)
        self.all_modified.add(norm)
        if role_name == "tester":
            self.tester_files.add(norm)
        elif role_name == "coder":
            self.coder_files.add(norm)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: callable
    needs_approval: bool = False
    requires_approval: callable = None
    pass_role: bool = False

    def should_approve(self, args: dict) -> bool:
        if self.needs_approval:
            return True
        if self.requires_approval is not None:
            return bool(self.requires_approval(args))
        return False

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _safe_path(workspace: Path, path: str) -> Path:
    resolved = (workspace / path).resolve()
    if not resolved.is_relative_to(workspace):
        raise ValueError(f"path escapes the workspace: {path}")
    return resolved


def _iter_workspace_files(workspace: Path, subdir: str = ".") -> list[str]:
    """Return sorted relative file paths, honoring .gitignore when inside a git repo."""
    target = _safe_path(workspace, subdir)
    if not target.exists():
        return []
    if target.is_file():
        return [target.relative_to(workspace).as_posix()]

    rel_prefix = "" if target == workspace else target.relative_to(workspace).as_posix() + "/"

    ignored_dir = subprocess.run(
        ["git", "check-ignore", "-q", "."],
        cwd=workspace,
        capture_output=True,
        text=True,
    )
    use_git = ignored_dir.returncode != 0
    git_proc = (
        subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=workspace,
            capture_output=True,
            text=True,
        )
        if use_git
        else None
    )
    if git_proc is not None and git_proc.returncode == 0:
        results = []
        for line in git_proc.stdout.splitlines():
            clean = line.strip()
            if not clean:
                continue
            if rel_prefix and not clean.startswith(rel_prefix):
                continue
            parts = set(Path(clean).parts)
            if parts & IGNORED_DIRS:
                continue
            if (workspace / clean).is_file():
                results.append(clean)
        return sorted(results)

    results = []
    for root, dirs, files in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        root_path = Path(root)
        for filename in sorted(files):
            full = root_path / filename
            results.append(full.relative_to(workspace).as_posix())
    return sorted(results)


def folder_tools(workspace: Path, guard: WorkspaceGuard):
    workspace = workspace.resolve()

    def _assert_coder_allowed(rel_path: str, role_name: str | None):
        if role_name == "coder" and guard.is_protected_from_coder(rel_path):
            raise PermissionError(
                f"Coder is blocked from modifying test file {rel_path!r}. "
                "If this test is defective or contradicts the Spec, return status='blocked' "
                "with a Test Dispute so the Orchestrator can route it back to Tester or Planner."
            )

    MAX_READ_LINES = 400
    MAX_READ_CHARS = 40_000

    def read_file(path, start_line=None, end_line=None):
        target = _safe_path(workspace, path)
        file_size = target.stat().st_size
        start = max(1, int(start_line or 1))
        requested_end = int(end_line) if end_line is not None else None
        if requested_end is not None and requested_end < start:
            raise ValueError(f"end_line ({requested_end}) must be >= start_line ({start})")

        selected = []
        total_lines = 0
        total_chars = 0
        truncated = False
        last_line_returned = start - 1

        with target.open("r", encoding="utf-8") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                total_lines = line_no
                if line_no < start:
                    continue
                if requested_end is not None and line_no > requested_end:
                    continue
                if truncated:
                    continue

                line = raw_line.rstrip("\r\n")
                formatted = (
                    f"{line_no}: {line}"
                    if (start_line is not None or end_line is not None or file_size > MAX_READ_CHARS)
                    else line
                )
                next_chars = total_chars + len(formatted) + (1 if selected else 0)
                if selected and (len(selected) >= MAX_READ_LINES or next_chars > MAX_READ_CHARS):
                    truncated = True
                    continue
                if not selected and len(formatted) > MAX_READ_CHARS:
                    selected.append(formatted[:MAX_READ_CHARS] + "... [line truncated]")
                    total_chars = MAX_READ_CHARS
                    last_line_returned = line_no
                    truncated = True
                    continue

                selected.append(formatted)
                total_chars = next_chars
                last_line_returned = line_no

        body = "\n".join(selected)
        if truncated or (requested_end is not None and requested_end < total_lines) or start > 1:
            if not selected:
                return f"(no lines in range {start}-{requested_end or total_lines}; file has {total_lines} lines, {file_size} bytes)"
            footer = (
                f"\n... [Showing lines {start}-{last_line_returned} of {total_lines} "
                f"({file_size} bytes total). Pass start_line and end_line to read another slice.]"
            )
            return body + footer
        return body

    def write_file(path, content, *, _role_name=None):
        target = _safe_path(workspace, path)
        rel_path = target.relative_to(workspace).as_posix()
        _assert_coder_allowed(rel_path, _role_name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        guard.record_write(_role_name, rel_path)
        return f"wrote {rel_path} ({len(content)} chars)"

    def edit_file(path, old_text, new_text, *, _role_name=None):
        target = _safe_path(workspace, path)
        rel_path = target.relative_to(workspace).as_posix()
        _assert_coder_allowed(rel_path, _role_name)
        if not target.exists():
            raise FileNotFoundError(f"file does not exist: {rel_path}")
        if not old_text:
            raise ValueError("old_text must be non-empty")
        content = target.read_text(encoding="utf-8")
        count = content.count(old_text)
        if count == 0:
            raise ValueError(f"old_text not found in {rel_path}")
        if count > 1:
            raise ValueError(f"old_text matched {count} times in {rel_path}; provide more surrounding context")
        updated = content.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        guard.record_write(_role_name, rel_path)
        return f"edited {rel_path} (replaced {len(old_text)} chars with {len(new_text)} chars)"

    def list_files(path="."):
        files = _iter_workspace_files(workspace, path)
        if not files:
            return "(empty workspace)"
        limit = 500
        if len(files) > limit:
            shown = "\n".join(files[:limit])
            return f"{shown}\n... ({len(files) - limit} more files omitted; pass a subdirectory path to narrow)"
        return "\n".join(files)

    def grep_search(pattern, path="."):
        if not pattern:
            raise ValueError("pattern must be non-empty")
        regex = re.compile(pattern)
        matches = []
        limit = 100
        for rel in _iter_workspace_files(workspace, path):
            full = workspace / rel
            try:
                if full.stat().st_size > 1_000_000:
                    continue
                raw = full.read_bytes()
                if b"\x00" in raw[:4096]:
                    continue
                text = raw.decode("utf-8", errors="ignore")
            except OSError:
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{rel}:{line_no}: {line[:200]}")
                    if len(matches) >= limit:
                        matches.append(f"... (truncated at {limit} matches)")
                        return "\n".join(matches)
        return "\n".join(matches) if matches else "(no matches)"

    return [
        Tool(
            "read_file",
            "Read a file from the Workspace (bounded to 400 lines / 40 KB per call; pass 1-based start_line and end_line to paginate large files).",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path inside Workspace"},
                    "start_line": {"type": "integer", "description": "Optional 1-based start line"},
                    "end_line": {"type": "integer", "description": "Optional 1-based end line"},
                },
                "required": ["path"],
            },
            read_file,
        ),
        Tool(
            "write_file",
            "Create or overwrite a file in the Workspace.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path inside Workspace"},
                    "content": {"type": "string", "description": "Full file contents"},
                },
                "required": ["path", "content"],
            },
            write_file,
            pass_role=True,
        ),
        Tool(
            "edit_file",
            "Surgically replace one exact occurrence of old_text with new_text in an existing Workspace file.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path inside Workspace"},
                    "old_text": {"type": "string", "description": "Exact existing text to replace (must appear once)"},
                    "new_text": {"type": "string", "description": "Replacement text"},
                },
                "required": ["path", "old_text", "new_text"],
            },
            edit_file,
            pass_role=True,
        ),
        Tool(
            "list_files",
            "List non-ignored files in the Workspace (gitignore-aware; skips .git, node_modules, .venv, dist, etc.).",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Optional relative subdirectory (default '.')"},
                },
            },
            list_files,
        ),
        Tool(
            "grep_search",
            "Search Workspace files for a regex pattern and return file:line matches.",
            {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regular expression pattern to search for"},
                    "path": {"type": "string", "description": "Optional relative subdirectory or file (default '.')"},
                },
                "required": ["pattern"],
            },
            grep_search,
        ),
    ]


def artifact_tools(state):
    """Read-only Run artifact tools enforcing the Eval Rubric holdout for Tester and Coder."""

    def read_artifact(name, *, _role_name=None):
        norm = Path(name).as_posix().lstrip("./")
        if _role_name in HOLDOUT_ROLES and norm in HOLDOUT_ARTIFACTS:
            raise PermissionError(f"artifact {norm!r} is held out from role {_role_name!r}")
        return state.read_artifact(norm)

    def list_artifacts(*, _role_name=None):
        items = state.list_artifacts()
        if _role_name in HOLDOUT_ROLES:
            items = [item for item in items if item not in HOLDOUT_ARTIFACTS]
        return "\n".join(items) if items else "(no artifacts)"

    return [
        Tool(
            "read_artifact",
            "Read a Run bookkeeping artifact (e.g. spec.md, research-summary.md, test-results.json).",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Artifact filename in the Run folder"},
                },
                "required": ["name"],
            },
            read_artifact,
            pass_role=True,
        ),
        Tool(
            "list_artifacts",
            "List Run bookkeeping artifacts accessible to your role.",
            {"type": "object", "properties": {}},
            list_artifacts,
            pass_role=True,
        ),
    ]


def command_tool(workspace: Path, timeout: int = 120):
    def run_command(command):
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=workspace,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return json.dumps({
                "exit_code": proc.returncode,
                "stdout": proc.stdout[-4000:],
                "stderr": proc.stderr[-4000:],
            })
        except subprocess.TimeoutExpired:
            return json.dumps({"error": f"command timed out after {timeout}s"})

    return Tool(
        "run_command",
        f"Run a shell command in the Workspace (timeout {timeout}s). Use for tests, linters, builds, and eval checks.",
        {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute in the Workspace"},
            },
            "required": ["command"],
        },
        run_command,
        requires_approval=command_needs_approval,
    )


def clickup_tools(workspace: Path):
    """ClickUp REST tools. Only registered when CLICKUP_API_TOKEN is set."""
    token = os.environ.get("CLICKUP_API_TOKEN")
    if not token:
        return []

    def _request(method, path, **kwargs):
        resp = httpx.request(
            method,
            CLICKUP_BASE + path,
            headers={"Authorization": token},
            timeout=30,
            **kwargs,
        )
        resp.raise_for_status()
        return json.dumps(resp.json())[:4000]

    def get_task(task_id):
        return _request("GET", f"/task/{task_id}")

    def add_comment(task_id, comment):
        return _request("POST", f"/task/{task_id}/comment", json={"comment_text": comment})

    def update_task(task_id, payload):
        return _request("PUT", f"/task/{task_id}", json=json.loads(payload))

    def attach_document(task_id, path):
        file_path = _safe_path(workspace.resolve(), path)
        with file_path.open("rb") as f:
            return _request("POST", f"/task/{task_id}/attachment", files={"attachment": (file_path.name, f)})

    return [
        Tool(
            "clickup_get_task",
            "Read a ClickUp Ticket by ID.",
            {
                "type": "object",
                "properties": {"task_id": {"type": "string", "description": "ClickUp task ID"}},
                "required": ["task_id"],
            },
            get_task,
        ),
        Tool(
            "clickup_add_comment",
            "Add a comment to a ClickUp Ticket.",
            {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "description": "ClickUp task ID"},
                    "comment": {"type": "string", "description": "Comment text"},
                },
                "required": ["task_id", "comment"],
            },
            add_comment,
            needs_approval=True,
        ),
        Tool(
            "clickup_update_task",
            "Update a ClickUp Ticket (status, description, etc.).",
            {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "description": "ClickUp task ID"},
                    "payload": {"type": "string", "description": 'JSON object of fields, e.g. {"status": "done"}'},
                },
                "required": ["task_id", "payload"],
            },
            update_task,
            needs_approval=True,
        ),
        Tool(
            "clickup_attach_document",
            "Attach a Workspace file to a ClickUp Ticket.",
            {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "description": "ClickUp task ID"},
                    "path": {"type": "string", "description": "Relative path of the file to attach"},
                },
                "required": ["task_id", "path"],
            },
            attach_document,
            needs_approval=True,
        ),
    ]


def build_registry(state, guard: WorkspaceGuard | None = None):
    """Build the full tool registry for a Run."""
    guard = guard if guard is not None else WorkspaceGuard()
    tools = (
        folder_tools(state.workspace, guard)
        + artifact_tools(state)
        + [command_tool(state.workspace)]
        + clickup_tools(state.workspace)
    )
    return {tool.name: tool for tool in tools}
