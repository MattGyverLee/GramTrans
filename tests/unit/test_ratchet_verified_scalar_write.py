"""Class-wide ratchet R6 extension: no unverified scalar write.

R6 (#877) fenced collection ``Add``/``Insert``; the slice family then
moved to scalar seams (issues #878-#884): multistring ``set_String``,
``IStTxtPara.Contents`` assignment, RA/OA/bool/enum property sets --
a setter returning normally but storing nothing counted as landed.

This fence enumerates every raw scalar-write site in ``src/gramtrans``
from source (AST, per-row parametrize -- no census count):
``.set_String(`` calls, ``getattr(x, "set_String")`` fetches,
``setattr(`` calls, non-self attribute assignments, and cache-level
``SetObjProp``/``Replace``. Each row must be inside
``verified_write.py``, inside a ``verified_write``-family call (the
write lambda), or allowlisted below as python-internal (not an LCM
surface) or bespoke-verified (read-back marker stale-checked).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "gramtrans"
_HELPER = "Lib/verified_write.py"
_VERIFIED = {
    "verified_write", "verified_add", "verified_insert",
    "verified_setattr", "verified_setattr_or_raise",
    "verified_set_string", "verified_set_string_or_raise",
}

# (relpath, function) -> reason. Python-internal state (plan/context/
# UI/config objects) is not an LCM surface and cannot silently no-op
# in the LCM sense; bespoke entries must keep a read-back marker.
_ALLOWLIST = {
    ("Lib/config_views.py", "_rewrite_config"):
        "python-internal config rewrite state",
    ("Lib/debuglog.py", "enable_from_env"): "logging.Logger flag",
    ("Lib/debuglog.py", "_reset_for_tests"): "logging.Logger flag",
    ("Lib/deferred_links.py", "_swap_run_plan"):
        "python-internal run-plan context",
    ("Lib/deferred_links.py", "_patch_plan_attr"):
        "python-internal plan object patch/restore",
    ("Lib/matcher.py", "_natural_key_fn"): "function __name__/__doc__",
    ("Lib/matcher.py", "_natural_key_scope_fn"): "function __name__",
    ("Lib/report.py", "<module>"): "classmethod facade re-export",
    ("Lib/selection.py", "_build_pos_tree"):
        "python-internal accumulator tree",
    ("Lib/wordforms.py", "build_target_guid_index"):
        "python-internal context cache",
    ("Lib/wordforms.py", "_stash"): "python-internal context stash",
    ("standalone/crashlog.py", "install"): "sys/threading excepthook",
    ("Lib/scalar_fields.py", "copy_supplemental_fields"):
        "bespoke read-back + drop on mismatch (back/written)",
    ("Lib/reversals.py", "_set_reversal_form_alt"):
        "bespoke _confirm verified_write read-back + WRITE_FAILED report",
    ("Lib/custom_values.py", "_references"):
        "bespoke _verify read-back after SetObjProp/Replace",
}
# Whole subtrees that are python-internal UI state.
_ALLOW_PREFIXES = ("Lib/ui/",)

_READBACK_MARKERS = (
    "read-back", "readback", "read_back", "_verify", "WRITE_FAILED",
    "back !=", "back is None", "_confirm",
)


def _raw_sites():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == _HELPER:
            continue
        src = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
        funcs, verified_ids = {}, set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seg = ast.get_source_segment(src, node) or ""
                for sub in ast.walk(node):
                    funcs.setdefault(id(sub), (node.name, seg))
            if isinstance(node, ast.Call):
                fn = node.func
                name = (fn.attr if isinstance(fn, ast.Attribute)
                        else fn.id if isinstance(fn, ast.Name) else "")
                if name in _VERIFIED:
                    for sub in ast.walk(node):
                        verified_ids.add(id(sub))
        for node in ast.walk(tree):
            if id(node) in verified_ids:
                continue
            kind = None
            if isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Attribute) and fn.attr in (
                        "set_String", "SetObjProp", "Replace"):
                    kind = fn.attr
                elif isinstance(fn, ast.Name) and fn.id == "setattr":
                    kind = "setattr"
                elif (isinstance(fn, ast.Name) and fn.id == "getattr"
                        and len(node.args) >= 2
                        and isinstance(node.args[1], ast.Constant)
                        and node.args[1].value in ("set_String", "set_string")):
                    kind = 'getattr("set_String")'
            elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                tgts = node.targets if isinstance(node, ast.Assign) \
                    else [node.target]
                if any(isinstance(t, ast.Attribute)
                       and not (isinstance(t.value, ast.Name)
                                and t.value.id in ("self", "cls"))
                       for t in tgts):
                    kind = "attr-assign"
            if kind:
                fname, fsrc = funcs.get(id(node), ("<module>", ""))
                desc = (ast.get_source_segment(src, node) or "?")
                desc = " ".join(desc.split())[:90]
                rows.append((rel, fname, kind, node.lineno, desc, fsrc))
    return rows


_SITES = _raw_sites()


@pytest.mark.parametrize(
    "rel,fname,kind,lineno,desc,fsrc",
    _SITES,
    ids=[f"{r}:{ln} {f} {k}" for r, f, k, ln, _, _ in _SITES],
)
def test_raw_scalar_write_is_verified(rel, fname, kind, lineno, desc, fsrc):
    if rel.startswith(_ALLOW_PREFIXES):
        return
    key = (rel, fname)
    assert key in _ALLOWLIST, (
        f"{rel}:{lineno} {fname}: raw scalar write ({kind}: {desc}) "
        f"bypasses verified_write -- a silent no-op would pass as "
        f"landed. Route it through verified_setattr / "
        f"verified_set_string (or the _or_raise forms into the site's "
        f"existing drop/skip sink), or allowlist it here only if it is "
        f"python-internal state or already bespoke-verified."
    )
    reason = _ALLOWLIST[key]
    if reason.startswith("bespoke"):
        assert any(m in fsrc for m in _READBACK_MARKERS), (
            f"{rel}:{lineno} {fname}: allowlisted bespoke-verified "
            f"({reason}) but no read-back marker remains -- stale "
            f"exemption; route through verified_write or restore it."
        )


def test_allowlist_has_no_stale_entries():
    live = {(rel, fname) for rel, fname, _, _, _, _ in _SITES}
    stale = sorted(set(_ALLOWLIST) - live)
    assert not stale, (
        f"allowlist entries match no raw scalar-write site (converted "
        f"or removed -- delete the exemption): {stale}"
    )
