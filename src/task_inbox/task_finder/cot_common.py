"""Shared paths, configuration, and HTTP helpers for collect-outstanding-tasks.

Every external call goes through ``latchkey curl`` (the workspace's credential
gateway), so no secret ever lives in this skill.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

# The app's own data: the task list this writes and the user's check-offs and
# dismissals it reads. Relative to the workspace root, which every run starts
# from, as the app's; TASK_INBOX_DATA_DIR points it at a copy, as it does the app.
APP_DATA_DIR = Path(os.environ.get("TASK_INBOX_DATA_DIR", "data/.apps/task-inbox"))
# The task finder's durable state (raw records, model verdicts), beside the app's.
# Kept in the backup: model verdicts are paid for and raw records are what every
# task links back to.
DATA_DIR = Path(os.environ.get("COT_DATA_DIR", APP_DATA_DIR / "task-finder"))
# Slack messages the user reacted to with :look-later: (records, when each was
# first seen, and the marks that predate tracking). See cot_cloud.record_look_later.
LOOK_LATER_PATH = DATA_DIR / "look_later.json"
LOOK_LATER_EMOJI = "look-later"
# Downloaded copies of the Mac's databases (~1 GB). Rebuildable, so they live on
# disk outside the home tree (never /tmp, which is a small RAM disk).
MAC_CACHE_DIR = Path(
    os.environ.get("COT_MAC_CACHE_DIR", "/var/tmp/collect-outstanding-tasks")
)

# Who the list is for and which of their accounts to read. Personal, so it lives
# in the app's data, not here; the skill's "Set it up" section says what goes in it.
SETTINGS_PATH = Path(os.environ.get("COT_SETTINGS_PATH", DATA_DIR / "settings.json"))
FILE_SERVER = "http://latchkey-self.invalid/minds-api-proxy/api/v1/files"

DEFAULT_DAYS = 30
# Raw records are kept this many days past the look-back window, then evicted.
RAW_RETENTION_EXTRA_DAYS = 14

# Source key -> (task "source" label, tab). The tab rule the user confirmed.
SOURCES: dict[str, tuple[str, str]] = {
    "gmail-work": ("email", "work"),
    "slack": ("slack", "work"),
    "google-docs": ("google-docs", "work"),
    "notion": ("notion", "work"),
    "gmail-personal": ("email", "personal"),
    "imessage": ("text", "personal"),
    "whatsapp": ("whatsapp", "personal"),
}
SOURCE_LABELS = {
    "gmail-work": "Work email",
    "slack": "Slack",
    "google-docs": "Google Docs comments",
    "notion": "Notion to-do list",
    "gmail-personal": "Personal email",
    "imessage": "Texts",
    "whatsapp": "WhatsApp",
}
MAC_SOURCES = ("imessage", "whatsapp")




class FinderSettings(BaseModel):
    """The owner of the task list and their accounts (``settings.json``).

    Every field is optional: a source whose account is not set is skipped, and
    shows on the list as a gap saying so."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # The person whose tasks these are, as their messages name them ("Alex Rivera").
    name: str = ""
    # One or two sentences telling the model who they are and which addresses are
    # theirs. Built from the fields below when left empty.
    about: str = ""
    # Words a task's wording might use for them instead of "you" ("she", "her"):
    # such tasks are reworded to speak to them directly. Their name always is.
    pronouns: tuple[str, ...] = ()
    # Gmail addresses (each a latchkey Google account). The work one also reads
    # Google Docs comments.
    work_email: str = ""
    personal_email: str = ""
    # The latchkey account Notion is reached through, and the data source of the
    # to-do list to read ("collection://...").
    notion_account: str = ""
    notion_tasks_data_source: str = ""
    # The home folder on their Mac (texts, WhatsApp and contacts are read from it
    # through the Imbue Studio file server), e.g. "/Users/alex".
    mac_home: str = ""

    def owner(self) -> str:
        """How prompts name the owner."""
        return self.name or "the user"

    def about_line(self) -> str:
        if self.about:
            return self.about
        emails = [e for e in (self.work_email, self.personal_email) if e]
        if not emails:
            return ""
        return f"Their email address{'es are' if len(emails) > 1 else ' is'} {' and '.join(emails)}."


def load_settings(path: Path | None = None) -> FinderSettings:
    return FinderSettings.model_validate(read_json(path or SETTINGS_PATH, {}))


# Google signals per-minute quota with a 403, not a 429.
RATE_LIMITED = re.compile(
    r"rateLimitExceeded|userRateLimitExceeded|Quota exceeded|RESOURCE_EXHAUSTED"
)


class SourceError(RuntimeError):
    """A source could not be read; the run continues without it."""


class SourceNotSetUp(SourceError):
    """A source whose account is not in settings.json; it is skipped."""


def require(value: str, what: str) -> str:
    if not value:
        raise SourceNotSetUp(f"not set up: add {what} to the task finder's settings.json")
    return value


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(ts: dt.datetime) -> str:
    return (
        ts.astimezone(dt.timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def parse_iso(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def cutoff(days: int, now: dt.datetime | None = None) -> dt.datetime:
    return (now or now_utc()) - dt.timedelta(days=days)


def latchkey_curl(
    url: str,
    *,
    account: str | None = None,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: str | None = None,
    extra: list[str] | None = None,
    timeout: float = 120,
) -> subprocess.CompletedProcess[bytes]:
    argv = ["latchkey"]
    if account:
        argv += ["--account", account]
    argv += ["curl", "-sS", "-X", method]
    for k, v in (headers or {}).items():
        argv += ["-H", f"{k}: {v}"]
    if data is not None:
        argv += ["--data-binary", data]
    argv += extra or []
    argv.append(url)
    try:
        return subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        # Same shape as curl's own timeout (exit 28), so callers handle one case.
        return subprocess.CompletedProcess(
            argv, 28, exc.stdout or b"", exc.stderr or b"timed out"
        )


def get_json(
    url: str,
    *,
    account: str | None = None,
    retries: int = 4,
    backoff: float = 5,
    **kw: Any,
) -> Any:
    """GET (or other method) returning parsed JSON, retrying rate limits and 5xx."""
    last = ""
    for attempt in range(retries + 1):
        proc = latchkey_curl(url, account=account, extra=["-w", "\n%{http_code}"], **kw)
        out = proc.stdout.decode("utf-8", "replace")
        body, _, code = out.rpartition("\n")
        if proc.returncode == 0 and code.isdigit():
            status = int(code)
            if (
                status == 429
                or status >= 500
                or (status == 403 and RATE_LIMITED.search(body))
            ):
                last = f"HTTP {status}: {body[:300]}"
                time.sleep(backoff * 2**attempt)
                continue
            try:
                parsed = json.loads(body)
            except ValueError as exc:
                raise SourceError(f"HTTP {status}, not JSON: {body[:300]}") from exc
            if status >= 400:
                raise SourceError(f"HTTP {status}: {json.dumps(parsed)[:300]}")
            return parsed
        last = f"curl exit {proc.returncode}: {proc.stderr.decode('utf-8', 'replace')[:300]}"
        time.sleep(backoff * 2**attempt)
    raise SourceError(last)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def write_json(path: Path, value: Any) -> None:
    """Write atomically so a reader (the app) never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    os.replace(tmp, path)
