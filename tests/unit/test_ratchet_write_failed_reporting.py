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


# --- Generalized seam (#892-#910): every _safe swallow ---------------------
# #891 enumerated only verified-write raisers, so plain flexicon
# Set*/GetAll/apply calls wrapped in _safe escaped. Principle: a
# swallowed failure must reach dropped/exec_skips -- via on_error, via
# a None-check that reports, or be a named probe/fallback below.
# A new bare _safe site fails until classified here.
_SAFE_ALLOWLIST = {
    ("Lib/texts.py", "_text_fingerprint", "GetBaselineText"):
        "multi-source match probe; blank text legitimately None",
    ("Lib/texts.py", "_text_fingerprint", "GetText"):
        "multi-source match probe fallback",
    ("Lib/texts.py", "apply_texts", "Info"):
        "summary info line only; counts returned to caller",
    ("Lib/texts.py", "_create_text_tag", "Create"):
        "None falls through to raw create, whose None drops",
    ("Lib/texts.py", "_create_text_tag", "_raw_create_text_tag"):
        "None checked -> drop record",
    ("Lib/texts.py", "_create_paragraph", "_raw_create_paragraph"):
        "blank path: None checked by caller -> drop record",
    ("Lib/texts.py", "_apply_paragraphs",
     "_rebuild_segments_with_source_guids"):
        "content lands with auto segments; GUID loss logged by design",
    ("Lib/texts.py", "_apply_paragraphs", "_log_segment_guid_loss"):
        "the warning itself",
    ("Lib/texts.py", "_apply_paragraphs", "AppendSentence"):
        "None checked -> drop record",
    ("Lib/texts.py", "_set_if", "fn"):
        "only when caller supplied no dropped/ctx sink at all",
    ("Lib/wordforms.py", "_find_or_create_wordform", "Find"):
        "genuine find-or-create; Create failure reports",
    ("Lib/wordforms.py", "_find_or_create_wordform", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "_apply_glosses", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "apply_analyses", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "apply_morph_bundles", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "_bundle_referent", "fn"):
        "dual read path; present-but-unresolved reports downstream",
}


def _safe_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and _call_name(node) == "_safe"):
                continue
            if any(k.arg == "on_error" for k in node.keywords):
                continue  # failure routed to a sink by construction
            cur, fname = node, "<module>"
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname = cur.name
                    break
            inner = [_call_name(n) for n in ast.walk(node)
                     if isinstance(n, ast.Call) and n is not node
                     and _call_name(n) not in ("list", "len", "getattr")]
            rows.append((rel, fname, inner[-1] if inner else "?",
                         node.lineno))
    return rows


_SAFE_ROWS = _safe_rows()


@pytest.mark.parametrize(
    "rel,fname,inner,lineno", _SAFE_ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _SAFE_ROWS] or ["none"])
def test_safe_swallow_is_classified(rel, fname, inner, lineno):
    assert (rel, fname, inner) in _SAFE_ALLOWLIST, (
        f"{rel}:{lineno} in {fname}: bare _safe({inner}...) swallows "
        f"failures -- pass on_error= reporting to dropped/exec_skips, "
        f"check the None result and report, or allowlist with a "
        f"probe/fallback reason")


def test_safe_allowlist_has_no_stale_entries():
    live = {(rel, fname, inner) for rel, fname, inner, _ in _SAFE_ROWS}
    stale = set(_SAFE_ALLOWLIST) - live
    assert not stale, f"stale _safe allowlist entries: {stale}"
