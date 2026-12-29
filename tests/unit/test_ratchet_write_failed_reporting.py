"""Class-wide ratchet: WRITE_FAILED must reach a report sink.

R6 (#877/#888) made silent write no-ops *detectable*; the slice
family then moved to the reporting seam (issue #889): a detected
``WRITE_FAILED`` dying in ``_safe``'s debug log, or in a log-only
``if not ok:`` branch, never reaches ``dropped``/``exec_skips`` --
the Move report claims success while the write is lost.

This fence enumerates, from source (AST, per-row parametrize -- no
census count), every failure-handling site for a verified write:

* ``_safe(...)`` wrapping a WRITE_FAILED-raising call
  (``apply_residue``, ``*_or_raise``, ``restore_residue_history``);
* ``if not ok:`` / ``if not _ok:`` branches (the verified_write
  result contract) whose body only logs;
* broad ``except`` handlers around a WRITE_FAILED-raising call
  whose body only logs/passes.

Each row must route to a sink (dropped / exec_skips / record_failure
/ problems / outcome / failure-out list), return a reason/None to a
reporting caller, raise, or be allowlisted below with a reason
(already-reported cleanup, carrier fallback). Allowlist entries are
stale-checked: an entry whose site gains a sink fails.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "gramtrans"

_RAISERS = {
    "apply_residue", "_apply_residue", "restore_residue_history",
    "verified_setattr_or_raise", "verified_set_string_or_raise",
}
_SINK = re.compile(
    r"exec_skip|_append_dropped|dropped\.append|record_failure|"
    r"_record_\w+\(|problems\.append|_failure_out|wiring_failures|"
    r"outcome\s*=|_drop\w*\(|\bdrop\(|skips\.append|_skip\(|"
    r"report_sink|extra_skips|_report_\w+\(")
_LOG = re.compile(r"_log\.|log\.|logging|print\(|_log_scalar_write_failed")

# (relpath, function) -> reason the failure is already reported
# elsewhere or a fallback covers it. Stale-checked below.
_ALLOWLIST = {
    ("Lib/owned.py", "_clear_msenv_struct"):
        "cleanup after caller already reported the loss",
    ("Lib/categories.py", "_discard_partial_process_rule"):
        "discard cleanup; the skip it serves is already reported",
    ("Lib/categories.py", "_apply_reference_fields"):
        "_call_apply_reference already records the drop before ok=False",
}


def _call_name(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == "Lib/verified_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node

        def enclosing_fn(node):
            cur = node
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return cur.name
            return "<module>"

        for node in ast.walk(tree):
            # _safe(<raiser>) -- failure swallowed at debug level.
            if isinstance(node, ast.Call) and _call_name(node) == "_safe":
                inner = [n for n in ast.walk(node)
                         if isinstance(n, ast.Call)
                         and _call_name(n) in _RAISERS]
                for call in inner:
                    rows.append((rel, enclosing_fn(node), "safe",
                                 call.lineno, "log-only"))
            # if not ok: <log-only>
            if isinstance(node, ast.If) and re.fullmatch(
                    r"not (_?ok|landed|added|wired)",
                    ast.unparse(node.test).strip()):
                body = "\n".join(ast.unparse(s) for s in node.body)
                if _SINK.search(body) or "raise" in body or "return" in body:
                    continue
                if _LOG.search(body) or body.strip() in ("pass", "continue"):
                    rows.append((rel, enclosing_fn(node), "not-ok",
                                 node.lineno, "log-only"))
            # broad except around a raiser, log/pass only
            if isinstance(node, ast.Try):
                if not any(isinstance(n, ast.Call)
                           and _call_name(n) in _RAISERS
                           for s in node.body for n in ast.walk(s)):
                    continue
                for handler in node.handlers:
                    t = ast.unparse(handler.type) if handler.type else ""
                    if "Exception" not in t and "RuntimeError" not in t:
                        continue
                    body = "\n".join(ast.unparse(s) for s in handler.body)
                    if (_SINK.search(body) or "raise" in body
                            or "return" in body):
                        continue
                    rows.append((rel, enclosing_fn(node), "except",
                                 handler.lineno, "log-only"))
    return rows


_ROWS = _rows()


@pytest.mark.parametrize(
    "rel,fname,kind,lineno,verdict",
    _ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _ROWS] or ["none"])
def test_write_failed_reaches_a_sink(rel, fname, kind, lineno, verdict):
    assert (rel, fname) in _ALLOWLIST, (
        f"{rel}:{lineno} in {fname} ({kind}): WRITE_FAILED handling "
        f"is {verdict} -- route it to dropped/exec_skips via "
        f"_append_dropped_once_or_exec_skip (or return a reason to a "
        f"reporting caller), or allowlist with a reason")


def test_allowlist_has_no_stale_entries():
    live = {(rel, fname) for rel, fname, *_ in _ROWS}
    stale = set(_ALLOWLIST) - live
    assert not stale, f"stale allowlist entries (site gained a sink?): {stale}"
