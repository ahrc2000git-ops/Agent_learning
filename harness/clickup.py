"""ClickUp Ticket intake and completion comment helpers."""

import os
import re
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

CLICKUP_BASE = "https://api.clickup.com/api/v2"
_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")


def parse_clickup_id(ticket_ref: str) -> str:
    """Extract a ClickUp task ID from a ClickUp URL or bare task ID.

    Supports formats such as:
    - https://app.clickup.com/t/86a1b2c3d
    - https://app.clickup.com/t/1234567/86a1b2c3d
    - 86a1b2c3d
    """
    raw = (ticket_ref or "").strip()
    if not raw:
        raise ValueError("ClickUp ticket URL or ID cannot be empty.")

    if "://" in raw:
        parsed = urlparse(raw)
        segments = [seg for seg in parsed.path.split("/") if seg]
        if "t" not in segments:
            raise ValueError(f"Unrecognized ClickUp URL (expected '/t/<id>'): {ticket_ref!r}")
        t_idx = segments.index("t")
        after_t = segments[t_idx + 1:]
        if not after_t:
            raise ValueError(f"Missing ClickUp task ID in URL: {ticket_ref!r}")
        task_id = after_t[-1]
    else:
        task_id = raw

    if not _TASK_ID_RE.match(task_id):
        raise ValueError(f"Invalid ClickUp task ID: {task_id!r}")
    return task_id


def _clickup_token() -> str:
    load_dotenv()
    token = os.environ.get("CLICKUP_API_TOKEN")
    if not token:
        raise RuntimeError(
            "CLICKUP_API_TOKEN is not set. Add CLICKUP_API_TOKEN=... to your .env "
            "or export it in your environment."
        )
    return token


def _default_get(path: str) -> dict:
    resp = httpx.get(
        CLICKUP_BASE + path,
        headers={"Authorization": _clickup_token()},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _default_post(path: str, payload: dict) -> dict:
    resp = httpx.post(
        CLICKUP_BASE + path,
        headers={"Authorization": _clickup_token()},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def format_ticket_markdown(task_data: dict, comments: list[dict] | None = None) -> str:
    """Render a ClickUp task payload into clean Markdown for agents."""
    task_id = task_data.get("id", "")
    name = task_data.get("name") or "(untitled ticket)"
    status = (task_data.get("status") or {}).get("status") if isinstance(task_data.get("status"), dict) else task_data.get("status")
    url = task_data.get("url") or ""
    tags = [t.get("name", "") for t in (task_data.get("tags") or []) if isinstance(t, dict) and t.get("name")]
    description = (task_data.get("markdown_description") or task_data.get("text_content") or task_data.get("description") or "").strip()

    lines = [f"# ClickUp Ticket {task_id}: {name}"]
    meta = []
    if status:
        meta.append(f"Status: {status}")
    if tags:
        meta.append(f"Tags: {', '.join(tags)}")
    if url:
        meta.append(f"URL: {url}")
    if meta:
        lines.append(" | ".join(meta))

    lines += ["", "## Description", description or "(no description)"]

    comment_items = comments or []
    if comment_items:
        lines += ["", "## Comments"]
        for item in comment_items:
            author = (item.get("user") or {}).get("username") or "unknown"
            text = (item.get("comment_text") or "").strip()
            if text:
                lines.append(f"- **{author}**: {text}")

    return "\n".join(lines).strip()


def fetch_clickup_ticket(ticket_ref: str, *, fetcher=None) -> dict:
    """Fetch a ClickUp Ticket (task details + comments) by URL or task ID."""
    task_id = parse_clickup_id(ticket_ref)
    get_fn = fetcher or _default_get
    task_data = get_fn(f"/task/{task_id}")
    comments_resp = {}
    try:
        comments_resp = get_fn(f"/task/{task_id}/comment")
    except Exception:
        comments_resp = {}
    comments = comments_resp.get("comments", []) if isinstance(comments_resp, dict) else []
    return {
        "id": task_id,
        "name": task_data.get("name", ""),
        "url": task_data.get("url", ""),
        "status": (task_data.get("status") or {}).get("status") if isinstance(task_data.get("status"), dict) else task_data.get("status"),
        "raw": task_data,
        "comments": comments,
        "markdown": format_ticket_markdown(task_data, comments),
    }


def post_clickup_comment(task_id: str, comment_text: str, *, poster=None) -> dict:
    """Post a comment to a ClickUp Ticket's message/comment section."""
    clean_id = parse_clickup_id(task_id)
    post_fn = poster or _default_post
    return post_fn(f"/task/{clean_id}/comment", {"comment_text": comment_text})
