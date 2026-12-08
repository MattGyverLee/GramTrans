"""T045g / R6: a fail-closed GitHub issue-state check.

``check_issue(ref)`` wraps ``gh issue view N --json state`` with a timeout.
EVERY failure -- gh missing, network, API error, rate limit, timeout, bad
JSON -- maps to ``unverifiable``, never to ``open``. The message of an
unverifiable state says so and never says "closed".
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Callable, Optional

DEFAULT_REPO = "MattGyverLee/GramTrans"
STATE_OPEN = "open"
STATE_CLOSED = "closed"
STATE_UNVERIFIABLE = "unverifiable"

_REF = re.compile(r"^\s*(?:(?P<repo>[\w.-]+/[\w.-]+))?\s*#?(?P<num>\d+)\s*$")


@dataclass(frozen=True)
class IssueState:
    state: str          # open | closed | unverifiable
    checked_at: float
    detail: str
    ref: str = ""

    def as_dict(self) -> dict:
        return {"ref": self.ref, "state": self.state,
                "checked_at": self.checked_at, "detail": self.detail}


def parse_issue_ref(ref) -> Optional[tuple]:
    """``(repo, number)`` or None when the reference cannot be parsed.
    Accepts ``#N``, ``N`` and ``owner/repo#N``."""
    m = _REF.match(str(ref or ""))
    if not m:
        return None
    return (m.group("repo") or DEFAULT_REPO, int(m.group("num")))


def check_issue(ref, *, timeout_s: float = 20.0,
                runner: Optional[Callable] = None) -> IssueState:
    """Fail-closed: anything but a clean OPEN/CLOSED answer is unverifiable."""
    now = time.time()
    parsed = parse_issue_ref(ref)
    if parsed is None:
        return IssueState(STATE_UNVERIFIABLE, now,
                          "unverifiable: %r is not a parseable issue reference" % (ref,),
                          str(ref))
    repo, num = parsed
    run = runner or subprocess.run
    try:
        proc = run(["gh", "issue", "view", str(num), "--repo", repo,
                    "--json", "state"],
                   capture_output=True, text=True, timeout=timeout_s)
        if proc.returncode != 0:
            return IssueState(
                STATE_UNVERIFIABLE, now,
                "unverifiable: gh exited %s: %s"
                % (proc.returncode, (proc.stderr or "").strip()[:200]), str(ref))
        payload = json.loads(proc.stdout)
        raw = str(payload.get("state", "")).strip().lower()
    except Exception as exc:  # noqa: BLE001 -- fail closed on EVERYTHING
        return IssueState(STATE_UNVERIFIABLE, now,
                          "unverifiable: %s: %s" % (type(exc).__name__, exc), str(ref))
    if raw == "open":
        return IssueState(STATE_OPEN, now, "issue %s#%d is open" % (repo, num), str(ref))
    if raw == "closed":
        return IssueState(STATE_CLOSED, now, "issue %s#%d is CLOSED" % (repo, num), str(ref))
    return IssueState(STATE_UNVERIFIABLE, now,
                      "unverifiable: unexpected state %r" % (raw,), str(ref))
